"""Build the inactive weak-label candidate from a V1.1 build, or activate it.

Without ``--acceptance`` the output holds no eligible row. With it, the output is a full
V1.1 folder that ``TwoStructuresDataset`` and the V2.1 builder can read.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
from pathlib import Path
import shutil

from surgcoach.data.io_safety import ensure_safe_output_dir, sha256_bytes, sha256_file, write_verified_text
from surgcoach.data.two_structures import V1_1_REQUIRED_COLUMNS, validate_manifest_records_v1
from surgcoach.data.weak_labels import (
    LEDGER, MANIFEST, SEGMENT_COLUMNS, SURGERIES, activate, candidate_rows, candidate_text, select_segments, summarize,
    verify_activation,
)
from surgcoach.data.splits import SPLIT_SHA256, split_map


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def to_csv(columns, rows) -> str:
    out = io.StringIO()
    writer = csv.DictWriter(out, fieldnames=columns, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return out.getvalue()


def build(v11: Path, splits_path: Path, out: Path, acceptance: Path | None = None, *,
          split_sha256: str = SPLIT_SHA256) -> dict[str, object]:
    out = ensure_safe_output_dir(out, protected_dirs=(v11,))
    if sha256_file(splits_path) != split_sha256:
        raise ValueError("The split file is not the frozen split")
    recorded = json.loads((v11 / "summary.json").read_text(encoding="utf-8"))["sha256"]
    for name in (MANIFEST, LEDGER, SURGERIES):
        if sha256_file(v11 / name) != recorded[name]:
            raise ValueError(f"{name} does not match the digest in the V1.1 summary")
    splits = json.loads(splits_path.read_text(encoding="utf-8"))
    segments = select_segments(read_csv(v11 / LEDGER), {v: s for s, videos in splits.items() for v in videos})
    held = {r["video_id"] for r in read_csv(v11 / SURGERIES) if int(r["held_surgery"])}
    if any(s["status"] == "candidate" and s["video_id"] in held for s in segments):
        raise ValueError("A held operation reached the candidate")
    rows = candidate_rows(segments)
    text = candidate_text(rows)
    summary = {**summarize(segments), "source_sha256": {n: recorded[n] for n in (MANIFEST, LEDGER, SURGERIES)},
               "split_sha256": split_sha256, "candidate_rows": len(rows), "candidate_sha256": sha256_bytes(text.encode())}
    if acceptance is not None:
        record = json.loads(acceptance.read_text(encoding="utf-8"))
        if out.is_dir() and any(out.iterdir()):
            raise ValueError("Activate into an empty folder, so that no inactive summary stays beside active labels")
        active = activate(read_csv(v11 / MANIFEST), rows, record)
        validate_manifest_records_v1(active, splits_v1=splits, held_surgeries=held)
        write_verified_text(out / MANIFEST, to_csv(V1_1_REQUIRED_COLUMNS, active))
        for name in (LEDGER, SURGERIES):
            shutil.copyfile(v11 / name, out / name)
        summary.update(active=True, acceptance=record, eligible_rows={
            "training": sum(int(r["training_eligible"]) for r in active),
            "validation": sum(int(r["evaluation_eligible"]) for r in active)})
        summary["output_sha256"] = {**{n: sha256_file(out / n) for n in (MANIFEST, LEDGER, SURGERIES)},
                                    "weak_candidate_rows.csv": summary["candidate_sha256"]}
    write_verified_text(out / "weak_candidate_rows.csv", text)
    write_verified_text(out / "weak_segments.csv", to_csv(SEGMENT_COLUMNS, segments))
    # The reviewer must not see the published grade first.
    blind = [c for c in SEGMENT_COLUMNS if c != "grade"]
    write_verified_text(out / "review_worklist.csv",
                        to_csv(blind, [{c: s[c] for c in blind} for s in segments if s["status"] == "review"]))
    write_verified_text(out / "weak_summary.json", json.dumps(summary, indent=2, sort_keys=True) + "\n")
    if acceptance is not None:
        verify_activation(out / MANIFEST, split_map(splits))
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--v1-1-dir", type=Path, required=True)
    parser.add_argument("--splits-v1", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--acceptance", type=Path, help="Acceptance record of the project lead")
    args = parser.parse_args()
    print(json.dumps(build(args.v1_1_dir, args.splits_v1, args.out_dir, args.acceptance), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
