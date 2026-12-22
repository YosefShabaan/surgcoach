"""Build SurgCoach Data Release v3.0 (VQA + Teacher VLM + Case-locked RAG manifest).

Combines strictly anchored to frozen manifests/v1.0/splits_v1.json (zero leakage):
  - Cholec80-VQA (Classification + Sentence; video01..video40, domain="cholec80")
  - SSG-VQA (45 Cholec80 surgeries incl. 5 _clean/_old variant pairs mapped to canonical
    videoXX so both variants share the exact V1 split; drops blank answers)
  - SurgViVQA / REAL-Colon-VQA (in_template + out_template; 6 colonoscopy surgeries
    routed strictly to split="ood_test", domain="surgvivqa_colon"; frame_idx = max clip frame)
  - Read-only inventory summary of CholecInstanceSeg (no image copying).

Outputs:
  - manifests/v3.0/manifest_vqa_v3.jsonl (11 fields per JSONL record)
  - manifests/v3.0/summary_v3.json (counts, breakdowns, drops, inventory, SHA-256 digests)

Implemented with Python 3.12 stdlib only so it runs identically offline and in Colab.
"""
from __future__ import annotations

import argparse
from collections import Counter
from collections.abc import Iterator
import csv
import hashlib
import json
from pathlib import Path
import re
from typing import Any
import zipfile

MANIFEST_V3_FIELDS = (
    "sample_id",
    "dataset",
    "video_id",
    "frame_idx",
    "timestamp_sec",
    "split",
    "domain",
    "img_relpath",
    "question",
    "answer",
    "question_type",
)

VALID_SPLITS = {"train", "val", "test", "ood_test"}
VALID_DOMAINS = {"cholec80", "surgvivqa_colon"}
VALID_DATASETS = {
    "cholec80_vqa_cls",
    "cholec80_vqa_sent",
    "ssg_vqa",
    "surgvivqa_in",
    "surgvivqa_out",
}


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load_frozen_v1_splits(splits_json: Path) -> tuple[dict[str, list[str]], dict[str, str]]:
    """Load and validate frozen V1 surgery-level splits (train/val/test)."""
    raw = json.loads(splits_json.read_text(encoding="utf-8"))
    if set(raw.keys()) != {"train", "val", "test"}:
        raise ValueError(f"Unexpected split keys in {splits_json}: {sorted(raw.keys())}")
    splits = {k: [str(v) for v in raw[k]] for k in ("train", "val", "test")}
    vid_to_split: dict[str, str] = {}
    for sp, vids in splits.items():
        for v in vids:
            if v in vid_to_split:
                raise ValueError(f"Surgery leakage in {splits_json}: {v} in {vid_to_split[v]} and {sp}")
            vid_to_split[v] = sp
    return splits, vid_to_split


def load_cholec80_durations(cholec80_dir: Path | None) -> dict[str, int]:
    """Load Cholec80 max integer seconds from phase_annotations (optional validation)."""
    if cholec80_dir is None:
        return {}
    phase_dir = cholec80_dir / "phase_annotations"
    if not phase_dir.is_dir():
        return {}
    durations: dict[str, int] = {}
    for pfile in sorted(phase_dir.glob("video*-phase.txt")):
        vid = pfile.stem.replace("-phase", "")
        with pfile.open("r", encoding="utf-8") as f:
            n_rows = sum(1 for _ in f) - 1
        if vid in {"video15", "video37"} and n_rows % 25 == 2:
            n_rows -= 1
        durations[vid] = (n_rows - 1) // 25
    return durations


def classify_cholec80_vqa_question(question: str) -> str:
    """Assign a clean question_type category for Cholec80-VQA questions."""
    ql = question.strip().lower()
    if ql == "what is the phase of image?":
        return "phase_recognition"
    if ql == "how many tools are operating?":
        return "tool_count"
    if ql.startswith("is ") and " used in " in ql:
        return "tool_in_phase"
    return "other"


def _make_record(
    *,
    sample_id: str,
    dataset: str,
    video_id: str,
    frame_idx: int,
    timestamp_sec: int,
    split: str,
    domain: str,
    img_relpath: str,
    question: str,
    answer: str,
    question_type: str,
) -> dict[str, Any]:
    return {
        "sample_id": sample_id,
        "dataset": dataset,
        "video_id": video_id,
        "frame_idx": frame_idx,
        "timestamp_sec": timestamp_sec,
        "split": split,
        "domain": domain,
        "img_relpath": img_relpath,
        "question": question,
        "answer": answer,
        "question_type": question_type,
    }


def iter_cholec80_vqa_records(
    vqa_dir: Path,
    vid_to_split: dict[str, str],
    durations: dict[str, int],
    dropped: dict[str, Counter[str]],
) -> Iterator[dict[str, Any]]:
    """Stream Cholec80-VQA Classification and Sentence QA pairs from raw ZIP archives."""
    specs = (
        ("Classification.zip", "cholec80_vqa_cls"),
        ("Sentence.zip", "cholec80_vqa_sent"),
    )
    for zip_name, dataset in specs:
        zip_path = vqa_dir / "raw" / zip_name
        if not zip_path.exists():
            raise FileNotFoundError(f"Missing Cholec80-VQA archive: {zip_path}")
        with zipfile.ZipFile(zip_path, "r") as zf:
            members = sorted(
                n
                for n in zf.namelist()
                if not n.endswith("/")
                and "__MACOSX" not in n
                and not Path(n).name.startswith("._")
                and n.endswith("_QA.txt")
            )
            for member in members:
                parts = member.split("/")
                if len(parts) < 2 or not parts[-2].isdigit():
                    dropped[dataset]["malformed_path"] += 1
                    continue
                vid_num = int(parts[-2])
                video_id = f"video{vid_num:02d}"
                if video_id not in vid_to_split:
                    raise ValueError(f"Cholec80-VQA video {video_id} missing from frozen V1 splits")
                stem = Path(member).stem.replace("_QA", "")
                if not stem.isdigit():
                    dropped[dataset]["malformed_path"] += 1
                    continue
                frame_idx = int(stem)
                if frame_idx % 25 != 0:
                    raise ValueError(f"Unexpected non-1FPS frame_idx {frame_idx} in {zip_name}:{member}")
                timestamp_sec = frame_idx // 25
                if durations and timestamp_sec > durations[video_id]:
                    dropped[dataset]["out_of_bounds"] += 1
                    continue
                split = vid_to_split[video_id]
                text = zf.read(member).decode("utf-8", errors="replace")
                for line_idx, raw_line in enumerate(text.splitlines(), start=1):
                    line = raw_line.strip()
                    if not line:
                        continue
                    cols = line.split("|")
                    if len(cols) < 2:
                        dropped[dataset]["malformed_line"] += 1
                        continue
                    question = cols[0].strip()
                    answer = cols[1].strip()
                    if not question:
                        dropped[dataset]["blank_question"] += 1
                        continue
                    if not answer:
                        dropped[dataset]["blank_answer"] += 1
                        continue
                    yield _make_record(
                        sample_id=f"{dataset}:{video_id}:{frame_idx}:{line_idx}",
                        dataset=dataset,
                        video_id=video_id,
                        frame_idx=frame_idx,
                        timestamp_sec=timestamp_sec,
                        split=split,
                        domain="cholec80",
                        img_relpath=f"{video_id}/{timestamp_sec:06d}.jpg",
                        question=question,
                        answer=answer,
                        question_type=classify_cholec80_vqa_question(question),
                    )


def iter_ssg_vqa_records(
    ssg_dir: Path,
    vid_to_split: dict[str, str],
    durations: dict[str, int],
    dropped: dict[str, Counter[str]],
) -> Iterator[dict[str, Any]]:
    """Stream SSG-VQA pairs from ssg-qa.zip, preserving _clean/_old provenance in sample_id."""
    zip_path = ssg_dir / "raw" / "ssg-qa.zip"
    if not zip_path.exists():
        raise FileNotFoundError(f"Missing SSG-VQA archive: {zip_path}")
    dataset = "ssg_vqa"
    with zipfile.ZipFile(zip_path, "r") as zf:
        members = sorted(
            n
            for n in zf.namelist()
            if n.endswith(".txt")
            and "__MACOSX" not in n
            and not Path(n).name.startswith("._")
            and Path(n).name.lower() != "readme.txt"
        )
        for member in members:
            parts = member.split("/")
            if len(parts) < 2:
                dropped[dataset]["malformed_path"] += 1
                continue
            native_folder = parts[-2]
            m_vid = re.match(r"VID(\d+)", native_folder)
            if not m_vid:
                dropped[dataset]["malformed_path"] += 1
                continue
            video_id = f"video{int(m_vid.group(1)):02d}"
            if video_id not in vid_to_split:
                raise ValueError(f"SSG-VQA folder {native_folder} -> {video_id} missing from V1 splits")
            stem = Path(member).stem
            if not stem.isdigit():
                dropped[dataset]["malformed_path"] += 1
                continue
            timestamp_sec = int(stem)
            if durations and timestamp_sec > durations[video_id]:
                dropped[dataset]["out_of_bounds"] += 1
                continue
            frame_idx = timestamp_sec * 25
            split = vid_to_split[video_id]
            text = zf.read(member).decode("utf-8", errors="replace")
            for line_idx, raw_line in enumerate(text.splitlines(), start=1):
                line = raw_line.strip()
                if not line:
                    continue
                cols = line.split("|")
                if len(cols) < 2:
                    dropped[dataset]["malformed_line"] += 1
                    continue
                question = cols[0].strip()
                answer = cols[1].strip()
                if not question:
                    dropped[dataset]["blank_question"] += 1
                    continue
                if not answer:
                    dropped[dataset]["blank_answer"] += 1
                    continue
                if len(cols) >= 5 and cols[3].strip():
                    q_type = cols[3].strip()
                elif len(cols) == 3:
                    q_type = "spatial_localization"
                else:
                    q_type = "scene_graph_qa"
                yield _make_record(
                    sample_id=f"{dataset}:{native_folder}:{timestamp_sec}:{line_idx}",
                    dataset=dataset,
                    video_id=video_id,
                    frame_idx=frame_idx,
                    timestamp_sec=timestamp_sec,
                    split=split,
                    domain="cholec80",
                    img_relpath=f"{video_id}/{timestamp_sec:06d}.jpg",
                    question=question,
                    answer=answer,
                    question_type=q_type,
                )


def iter_surgvivqa_records(
    surgvivqa_dir: Path,
    dropped: dict[str, Counter[str]],
) -> Iterator[dict[str, Any]]:
    """Stream SurgViVQA (REAL-Colon-VQA) in/out template QA pairs strictly to split='ood_test'."""
    specs = (
        ("in_template.jsonl", "surgvivqa_in"),
        ("out_template.jsonl", "surgvivqa_out"),
    )
    for fname, dataset in specs:
        fpath = surgvivqa_dir / "raw" / fname
        if not fpath.exists():
            raise FileNotFoundError(f"Missing SurgViVQA file: {fpath}")
        with fpath.open("r", encoding="utf-8") as f:
            for line_no, raw_line in enumerate(f, start=1):
                line = raw_line.strip()
                if not line:
                    continue
                try:
                    row = json.loads(line)
                except json.JSONDecodeError:
                    dropped[dataset]["malformed_json"] += 1
                    continue
                video_id = str(row.get("video_id", "")).strip()
                if not video_id:
                    dropped[dataset]["missing_video_id"] += 1
                    continue
                frame_numbers = row.get("frame_numbers")
                if not isinstance(frame_numbers, list) or not frame_numbers:
                    dropped[dataset]["missing_frames"] += 1
                    continue
                question = str(row.get("question", "")).strip()
                answer = str(row.get("answer", "")).strip()
                if not question:
                    dropped[dataset]["blank_question"] += 1
                    continue
                if not answer:
                    dropped[dataset]["blank_answer"] += 1
                    continue
                # Use clip endpoint (max frame index) for strict causal replay compatibility
                frame_idx = max(int(x) for x in frame_numbers)
                timestamp_sec = frame_idx // 25
                raw_id = str(row.get("id", f"row_{line_no}")).strip() or f"row_{line_no}"
                q_type = str(row.get("question_type", "unknown")).strip() or "unknown"
                yield _make_record(
                    sample_id=f"{dataset}:{line_no}:{raw_id}",
                    dataset=dataset,
                    video_id=video_id,
                    frame_idx=frame_idx,
                    timestamp_sec=timestamp_sec,
                    split="ood_test",
                    domain="surgvivqa_colon",
                    img_relpath=f"surgvivqa_colon/{video_id}/{frame_idx:06d}.jpg",
                    question=question,
                    answer=answer,
                    question_type=q_type,
                )


def inventory_cholec_instance_seg(
    seg_dir: Path,
    vid_to_split_v1: dict[str, str],
) -> dict[str, Any]:
    """Read-only inventory of CholecInstanceSeg metadata (no image extraction or copying)."""
    meta_csv = seg_dir / "raw" / "cholecinstanceseg_metadata.csv"
    if not meta_csv.exists():
        raise FileNotFoundError(f"Missing CholecInstanceSeg metadata CSV: {meta_csv}")

    by_source: Counter[str] = Counter()
    by_native_split: Counter[str] = Counter()
    vids_by_source: dict[str, set[str]] = {}
    total = 0

    with meta_csv.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            total += 1
            src = str(row["Source_Dataset"]).strip()
            sp = str(row["Dataset_Split"]).strip()
            vid = str(row["Video_ID"]).strip()
            by_source[src] += 1
            by_native_split[sp] += 1
            vids_by_source.setdefault(src, set()).add(vid)

    def _to_c80_vid(native_vid: str) -> str | None:
        m = re.fullmatch(r"VID(\d+)", native_vid)
        if not m:
            return None
        num = int(m.group(1))
        return f"video{num:02d}" if num <= 80 else None

    all_native_vids = set().union(*vids_by_source.values()) if vids_by_source else set()
    c80_overlap = sorted(
        {c80 for v in all_native_vids if (c80 := _to_c80_vid(v)) in vid_to_split_v1}
    )
    non_c80_t50 = sorted(
        v for v in vids_by_source.get("CholecT50", set()) if _to_c80_vid(v) is None
    )

    return {
        "metadata_csv": "CholecInstanceSeg/raw/cholecinstanceseg_metadata.csv",
        "total_annotation_files": total,
        "by_source_dataset": {k: int(by_source[k]) for k in sorted(by_source)},
        "by_native_split": {k: int(by_native_split[k]) for k in sorted(by_native_split)},
        "unique_video_counts_by_source": {k: len(vids_by_source[k]) for k in sorted(vids_by_source)},
        "video_ids_by_source": {k: sorted(vids_by_source[k]) for k in sorted(vids_by_source)},
        "cholec80_overlap_videos_count": len(c80_overlap),
        "non_cholec80_t50_videos": non_c80_t50,
    }


def _validate_stream_record(rec: dict[str, Any], vid_to_split_v1: dict[str, str]) -> None:
    if tuple(rec.keys()) != MANIFEST_V3_FIELDS:
        raise ValueError(f"Record keys mismatch: {tuple(rec.keys())}")
    ds = rec["dataset"]
    sp = rec["split"]
    dom = rec["domain"]
    vid = rec["video_id"]
    if ds not in VALID_DATASETS:
        raise ValueError(f"Invalid dataset: {ds!r}")
    if sp not in VALID_SPLITS:
        raise ValueError(f"Invalid split: {sp!r}")
    if dom not in VALID_DOMAINS:
        raise ValueError(f"Invalid domain: {dom!r}")
    if dom == "cholec80":
        if vid not in vid_to_split_v1 or vid_to_split_v1[vid] != sp:
            raise ValueError(
                f"Cholec80 split drift for {vid}: {sp!r} != frozen V1 {vid_to_split_v1.get(vid)!r}"
            )
    elif dom == "surgvivqa_colon" and sp != "ood_test":
        raise ValueError(f"surgvivqa_colon video {vid} must be in 'ood_test', got {sp!r}")
    if not str(rec["question"]).strip() or not str(rec["answer"]).strip() or not str(rec["question_type"]).strip():
        raise ValueError(f"Blank question/answer/question_type in {rec['sample_id']}")


def build_v3_release(
    *,
    raw_root: Path,
    splits_v1_path: Path,
    out_dir: Path,
    check_durations: bool = True,
) -> dict[str, Any]:
    """Stream all V3 VQA records to manifest_vqa_v3.jsonl and write summary_v3.json."""
    splits_v1, vid_to_split_v1 = load_frozen_v1_splits(splits_v1_path)
    durations = load_cholec80_durations(raw_root / "Cholec80") if check_durations else {}

    out_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = out_dir / "manifest_vqa_v3.jsonl"
    summary_path = out_dir / "summary_v3.json"

    dropped: dict[str, Counter[str]] = {ds: Counter() for ds in sorted(VALID_DATASETS)}
    ds_rows: Counter[str] = Counter()
    ds_vids: dict[str, set[str]] = {}
    ds_by_split: dict[str, Counter[str]] = {}
    sp_rows: Counter[str] = Counter()
    sp_vids: dict[str, set[str]] = {s: set() for s in VALID_SPLITS}
    sp_domains: dict[str, Counter[str]] = {}
    dom_rows: Counter[str] = Counter()
    dom_vids: dict[str, set[str]] = {}
    dom_splits: dict[str, Counter[str]] = {}
    qtype_counts: Counter[str] = Counter()
    all_vids: set[str] = set()
    total_rows = 0

    hasher = hashlib.sha256()
    streams = (
        iter_cholec80_vqa_records(raw_root / "Cholec80-VQA", vid_to_split_v1, durations, dropped),
        iter_ssg_vqa_records(raw_root / "SSG-VQA", vid_to_split_v1, durations, dropped),
        iter_surgvivqa_records(raw_root / "SurgViVQA", dropped),
    )

    seen_ids_by_ds: dict[str, set[str]] = {}
    with manifest_path.open("wb") as out_f:
        for stream in streams:
            seen_ids_by_ds.clear()
            for rec in stream:
                _validate_stream_record(rec, vid_to_split_v1)
                ds = rec["dataset"]
                sid = rec["sample_id"]
                seen_ds = seen_ids_by_ds.setdefault(ds, set())
                if sid in seen_ds:
                    raise ValueError(f"Duplicate sample_id detected: {sid}")
                seen_ds.add(sid)

                line_bytes = (json.dumps(rec, ensure_ascii=False) + "\n").encode("utf-8")
                out_f.write(line_bytes)
                hasher.update(line_bytes)

                vid = rec["video_id"]
                sp = rec["split"]
                dom = rec["domain"]
                qt = rec["question_type"]

                total_rows += 1
                all_vids.add(vid)
                ds_rows[ds] += 1
                ds_vids.setdefault(ds, set()).add(vid)
                ds_by_split.setdefault(ds, Counter())[sp] += 1
                sp_rows[sp] += 1
                sp_vids[sp].add(vid)
                sp_domains.setdefault(sp, Counter())[dom] += 1
                dom_rows[dom] += 1
                dom_vids.setdefault(dom, set()).add(vid)
                dom_splits.setdefault(dom, Counter())[sp] += 1
                qtype_counts[qt] += 1

    # Hard check: pairwise zero surgery leakage across all splits
    ordered_splits = ("train", "val", "test", "ood_test")
    for i in range(len(ordered_splits)):
        for j in range(i + 1, len(ordered_splits)):
            a, b = ordered_splits[i], ordered_splits[j]
            overlap = sp_vids[a] & sp_vids[b]
            if overlap:
                raise ValueError(f"Surgery leakage between {a} and {b}: {sorted(overlap)}")

    seg_inventory = inventory_cholec_instance_seg(raw_root / "CholecInstanceSeg", vid_to_split_v1)
    v1_splits_sha = sha256_file(splits_v1_path)

    dropped_by_ds = {
        ds: {reason: int(cnt) for reason, cnt in sorted(counter.items())}
        for ds, counter in sorted(dropped.items())
        if counter
    }
    total_dropped = sum(sum(c.values()) for c in dropped.values())

    summary: dict[str, Any] = {
        "release": "v3.0",
        "anchored_to": "manifests/v1.0/splits_v1.json",
        "v1_splits_sha256": v1_splits_sha,
        "total_qa_pairs": total_rows,
        "total_unique_surgeries": len(all_vids),
        "per_dataset_counts": {
            ds: {
                "rows": int(ds_rows[ds]),
                "unique_surgeries": len(ds_vids.get(ds, set())),
                "by_split": {s: int(ds_by_split.get(ds, Counter())[s]) for s in sorted(ds_by_split.get(ds, Counter()))},
            }
            for ds in sorted(ds_rows)
        },
        "per_split_counts": {
            sp: {
                "rows": int(sp_rows[sp]),
                "unique_surgeries": len(sp_vids[sp]),
                "domains": {d: int(sp_domains.get(sp, Counter())[d]) for d in sorted(sp_domains.get(sp, Counter()))},
            }
            for sp in ordered_splits
        },
        "per_domain_counts": {
            dom: {
                "rows": int(dom_rows[dom]),
                "unique_surgeries": len(dom_vids[dom]),
                "splits": {s: int(dom_splits[dom][s]) for s in sorted(dom_splits[dom])},
            }
            for dom in sorted(dom_rows)
        },
        "question_type_distribution": {k: int(v) for k, v in qtype_counts.most_common()},
        "dropped_invalid_rows": {
            "total": int(total_dropped),
            "by_dataset": dropped_by_ds,
        },
        "cholec_instance_seg_inventory": seg_inventory,
        "sha256": {
            "splits_v1.json": v1_splits_sha,
            "manifest_vqa_v3.jsonl": hasher.hexdigest(),
        },
    }
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="Build SurgCoach Data Release v3.0 VQA manifest.")
    parser.add_argument("--raw-root", type=Path, required=True, help="Path to read-only MyDrive/cholec")
    parser.add_argument("--splits-v1", type=Path, required=True, help="Path to frozen manifests/v1.0/splits_v1.json")
    parser.add_argument("--out-dir", type=Path, default=Path("manifests/v3.0"))
    parser.add_argument(
        "--skip-duration-check",
        action="store_true",
        help="Skip cross-checking Cholec80 timestamps against phase_annotations durations",
    )
    args = parser.parse_args()

    summary = build_v3_release(
        raw_root=args.raw_root,
        splits_v1_path=args.splits_v1,
        out_dir=args.out_dir,
        check_durations=not args.skip_duration_check,
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
