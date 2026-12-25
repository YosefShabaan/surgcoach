"""Make a private, blinded review package for the Two Structures segments that need a person.

One folder per split, so that a training reviewer never sees validation. Segments get a random review
number, and the published grade is left out everywhere. The page works offline: it shows full-size frames,
takes the answers and saves them as CSV. Nothing in the package changes a label.
"""
from __future__ import annotations

import argparse
import csv
import html
import json
from pathlib import Path
import random
import shutil
import tempfile

import numpy as np

from surgcoach.data.io_safety import ensure_safe_output_dir, sha256_file, write_verified_text
from surgcoach.data.splits import SPLIT_SHA256, frozen_split_of
from surgcoach.data.two_structures import HELD_SURGERIES
from surgcoach.data.weak_labels import LEDGER, policy_sha256

REASONS = {
    "overlapping_segment": "Its time overlaps another published segment. Set the correct start and end.",
    "other_clock_issue_in_recording": "Another segment of this recording has an impossible time. Check that the pictures fit this one.",
    "shorter_than_min_seconds": "It is shorter than three seconds. Decide whether it can be graded at all.",
}
ANSWERS = ("start_correct", "end_correct", "new_start", "new_end", "visibility", "two_structures", "confidence", "comment")
PAGE = """<!doctype html><meta charset="utf-8"><title>Two Structures review</title>
<style>body{font:16px system-ui;margin:2rem auto;max-width:1500px;padding:0 1rem}section{border-top:2px solid #888;padding:1rem 0}
.f{display:grid;grid-template-columns:repeat(auto-fill,minmax(340px,1fr));gap:6px}figure{margin:0}img{width:100%}figcaption{font-size:14px}
.out figcaption{color:#a33}.a{display:flex;flex-wrap:wrap;gap:12px;margin-top:10px}label{display:flex;flex-direction:column;font-size:14px}</style>
<h1>Two Structures review: SPLIT</h1>
<ol><li>Read the project definition of Two Structures first. Work alone and do not look up the published grade.</li>
<li>Red captions are pictures outside the segment, for context only.</li>
<li>Answer visibility before the grade. If the area cannot be judged, choose "not assessable" and leave the grade empty.</li>
<li>Grade what the pictures show: 0, 1 or 2 of the published scale. Choose "unsure" rather than guess.</li>
<li>Press "Save answers" often. The file stays on your computer until you send it back.</li></ol>
<p><label>Your name <input id="who"></label> <button onclick="save()">Save answers</button></p>BODY
<script>function save(){const who=document.getElementById('who').value.trim();if(!who){document.getElementById('who').focus();return}
const cols=COLUMNS;let t='review_id,'+cols.join(',')+',reviewer,saved_at\\n';const q=s=>'"'+String(s).replaceAll('"','""')+'"';
document.querySelectorAll('section').forEach(s=>{t+=[s.id,...cols.map(c=>s.querySelector('[name='+c+']').value),who,new Date().toISOString()].map(q).join(',')+'\\n'});
const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([t],{type:'text/csv'}));a.download='decisions_SPLIT.csv';a.click()}</script>"""


def form() -> str:
    def choice(name: str, text: str, options: tuple[str, ...]) -> str:
        return f'<label>{text}<select name="{name}"><option></option>' + "".join(f"<option>{o}</option>" for o in options) + "</select></label>"

    def field(name: str, text: str) -> str:
        return f'<label>{text}<input name="{name}"></label>'
    return ('<div class="a">' + choice("visibility", "Visibility", ("assessable", "partly assessable", "not assessable"))
            + choice("start_correct", "Start correct", ("yes", "no", "unsure")) + choice("end_correct", "End correct", ("yes", "no", "unsure"))
            + field("new_start", "New start (s)") + field("new_end", "New end (s)")
            + choice("two_structures", "Two Structures", ("0", "1", "2", "unsure"))
            + choice("confidence", "Confidence", ("high", "medium", "low")) + field("comment", "Comment") + "</div>")


def times(start: int, end: int, last: int, inside: int = 12) -> list[tuple[int, bool]]:
    """Seconds to show: context before, evenly spaced seconds inside, context after."""
    middle = np.unique(np.linspace(start, end, min(inside, end - start + 1), dtype=int)).tolist()
    around = [t for t in (start - 10, start - 5, start - 2, end + 2, end + 5, end + 10) if 0 <= t <= last]
    return sorted([(t, True) for t in middle] + [(t, False) for t in around])


def save_frames(mp4: Path, seconds: dict[int, Path]) -> None:
    import av

    with av.open(str(mp4)) as box:
        stream = box.streams.video[0]
        first = float((stream.start_time or 0) * stream.time_base)
        for second, path in sorted(seconds.items()):
            box.seek(int((first + max(0, second - 2)) / stream.time_base), stream=stream, backward=True)
            for frame in box.decode(stream):
                if round((float(frame.pts * stream.time_base) - first) * 25) >= second * 25:
                    part = path.with_suffix(".part")
                    frame.to_image().convert("RGB").save(part, format="JPEG", quality=92)
                    part.replace(path)  # A stopped run leaves no half picture under the final name.
                    break
            else:
                raise ValueError(f"{mp4.name}: second {second} was not found")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--weak-dir", type=Path, required=True, help="Holds review_worklist.csv, which has no grade")
    parser.add_argument("--v1-1-dir", type=Path, required=True)
    parser.add_argument("--videos-dir", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True, help="Private folder")
    parser.add_argument("--seed", type=int, default=20261224)
    args = parser.parse_args()
    out = ensure_safe_output_dir(args.out_dir, raw_root=args.videos_dir)
    out.mkdir(parents=True, exist_ok=True)
    plan = {"seed": args.seed, "worklist_sha256": sha256_file(args.weak_dir / "review_worklist.csv"),
            "ledger_sha256": sha256_file(args.v1_1_dir / LEDGER)}
    if any(out.iterdir()) and (not (out / "plan.json").is_file() or json.loads((out / "plan.json").read_text()) != plan):
        raise SystemExit("The folder holds something else. Only the same package can be continued")
    write_verified_text(out / "plan.json", json.dumps(plan) + "\n")
    split_of = frozen_split_of()
    with (args.weak_dir / "review_worklist.csv").open(encoding="utf-8", newline="") as handle:
        work = list(csv.DictReader(handle))
    if "grade" in work[0] or any(split_of[r["video_id"]] != r["split"] or r["split"] not in ("train", "val") for r in work):
        raise ValueError("The work list shows a grade or a sealed recording")
    if any(r["video_id"] in HELD_SURGERIES for r in work):
        raise ValueError("The work list names a held recording")
    with (args.v1_1_dir / LEDGER).open(encoding="utf-8", newline="") as handle:
        span = {r["segment_id"]: (int(r["start_sec"]), int(r["end_sec"])) for r in csv.DictReader(handle)}
    with (args.v1_1_dir / "surgery_decisions_v1_1.csv").open(encoding="utf-8", newline="") as handle:
        last = {r["video_id"]: int(r["duration_sec"]) - 1 for r in csv.DictReader(handle)}
    random.Random(args.seed).shuffle(work)
    wanted: dict[str, dict[int, list[Path]]] = {}
    counts: dict[str, int] = {}
    for split, letter in (("train", "T"), ("val", "V")):
        folder, body, key, sheet = out / split, [], [], []
        (folder / "frames").mkdir(parents=True, exist_ok=True)
        for number, row in enumerate((r for r in work if r["split"] == split), 1):
            name, (start, end) = f"{letter}{number:03d}", span[row["segment_id"]]
            figures = []
            for second, inside in times(start, end, last[row["video_id"]]):
                path = folder / "frames" / f"{name}_{second:06d}.jpg"
                wanted.setdefault(row["video_id"], {}).setdefault(second, []).append(path)
                figures.append(f'<figure{"" if inside else " class=out"}><img loading="lazy" src="frames/{path.name}" alt="{second} s">'
                               f"<figcaption>{second} s{'' if inside else ' (outside)'}</figcaption></figure>")
            reason = REASONS[row["reason"]]
            body.append(f'<section id="{name}"><h2>{name} · {start} s to {end} s</h2><p>{html.escape(reason)}</p>'
                        f'<div class="f">{"".join(figures)}</div>{form()}</section>')
            key.append({"review_id": name, "segment_id": row["segment_id"], "video_id": row["video_id"], "start_sec": start,
                        "end_sec": end, "reason": row["reason"]})
            sheet.append({"review_id": name, "start_sec": start, "end_sec": end, "reason": reason, **dict.fromkeys(ANSWERS, ""), "reviewer": ""})
        page = PAGE.replace("BODY", "".join(body)).replace("SPLIT", split).replace("COLUMNS", json.dumps(ANSWERS))
        write_verified_text(folder / "index.html", page)
        private = out.with_name(out.name + "_key_for_the_data_team")  # Beside the package, so that sharing it does not share the key.
        private.mkdir(exist_ok=True)
        columns = (("review_id", "start_sec", "end_sec", "reason", *ANSWERS, "reviewer"),
                   ("review_id", "segment_id", "video_id", "start_sec", "end_sec", "reason"))
        for path, rows, names in ((folder / "decisions_blank.csv", sheet, columns[0]), (private / f"key_{split}.csv", key, columns[1])):
            with path.open("w", encoding="utf-8", newline="") as handle:
                writer = csv.DictWriter(handle, fieldnames=names)
                writer.writeheader()
                writer.writerows(rows)
        counts[split] = len(key)
    images = 0
    for video, seconds in sorted(wanted.items()):
        todo = {s: paths for s, paths in seconds.items() if not all(p.is_file() for p in paths)}
        if todo:
            with tempfile.TemporaryDirectory() as temp:
                local = Path(shutil.copyfile(args.videos_dir / f"{video}.mp4", Path(temp) / f"{video}.mp4"))
                save_frames(local, {s: paths[0] for s, paths in todo.items()})
            for paths in todo.values():
                for other in paths[1:]:
                    shutil.copyfile(paths[0], other.with_suffix(".part"))
                    other.with_suffix(".part").replace(other)
        images += sum(map(len, seconds.values()))
        print(video, len(seconds), flush=True)
    write_verified_text(out / "package.json", json.dumps({
        "version": "review-package/1", "segments": counts, "images": images, "policy_sha256": policy_sha256(),
        "split_sha256": SPLIT_SHA256, **plan, "published_grade_shown": False,
        "note": "Answers are advice until the project lead records how they are used."}, indent=2) + "\n")
    print("segments", counts, "images", images)


if __name__ == "__main__":
    main()
