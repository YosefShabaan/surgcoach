"""Unit tests for SurgCoach Data Release v3.0 builder, dataset, and CaseLockedRAGIndex."""
from __future__ import annotations

import json
from pathlib import Path
import zipfile

import pytest

from scripts.build_v3_release import (
    MANIFEST_V3_FIELDS,
    build_v3_release,
    classify_cholec80_vqa_question,
    sha256_file,
)
from surgcoach.data.vqa_v3 import (
    CaseLockedRAGIndex,
    SurgicalVQADataset,
    assert_case_locked_and_causal,
    validate_v3_jsonl,
)


def _create_synthetic_v3_root(tmp_path: Path) -> tuple[Path, Path]:
    raw_root = tmp_path / "cholec"
    splits_v1 = {"train": ["video01"], "val": ["video02"], "test": ["video03"]}
    splits_path = tmp_path / "splits_v1.json"
    splits_path.write_text(json.dumps(splits_v1, indent=2), encoding="utf-8")

    # 1. Cholec80 phase_annotations (durations)
    phase_dir = raw_root / "Cholec80" / "phase_annotations"
    phase_dir.mkdir(parents=True)
    for vid in ("video01", "video02", "video03"):
        lines = ["Frame\tPhase"] + [f"{i}\tPreparation" for i in range(251)]
        (phase_dir / f"{vid}-phase.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # 2. Cholec80-VQA zips
    vqa_raw = raw_root / "Cholec80-VQA" / "raw"
    vqa_raw.mkdir(parents=True)
    with zipfile.ZipFile(vqa_raw / "Classification.zip", "w") as zf:
        zf.writestr(
            "Classification/1/50_QA.txt",
            "what is the phase of image?|preparation\n"
            "how many tools are operating?|1\n"
            "is grasper used in preparation?|yes\n",
        )
        zf.writestr("Classification/2/25_QA.txt", "is hook used in preparation?|no\n")
        zf.writestr("Classification/1/._50_QA.txt", b"junk")

    with zipfile.ZipFile(vqa_raw / "Sentence.zip", "w") as zf:
        zf.writestr(
            "Sentence/1/50_QA.txt",
            "is grasper used in preparation?|grasper is used in preparation\n"
            "   |blank question dropped\n",
        )
        zf.writestr("Sentence/2/25_QA.txt", "is hook used in preparation?|   \n")

    # 3. SSG-VQA zip with _clean/_old variants for VID02, len 2/3/5, and blank answer
    ssg_raw = raw_root / "SSG-VQA" / "raw"
    ssg_raw.mkdir(parents=True)
    with zipfile.ZipFile(ssg_raw / "ssg-qa.zip", "w") as zf:
        zf.writestr(
            "ssg-qa/VID01/4.txt",
            "Which anatomical structures are present?|liver, gallbladder\n"
            "Which tools are present?|   \n"
            "What anatomy is at the top-mid of the frame ?|liver|[10.0, 20.0]\n"
            "What number of objects are visible?|1|single.json|count|NA\n",
        )
        zf.writestr("ssg-qa/VID02_clean/3.txt", "Which tools are present?|grasper\n")
        zf.writestr("ssg-qa/VID02_old/3.txt", "Which tools are present?|hook\n")
        zf.writestr("ssg-qa/README.txt", "readme ignored\n")

    # 4. SurgViVQA (REAL-Colon-VQA) with reused IDs and one blank answer
    svq_raw = raw_root / "SurgViVQA" / "raw"
    svq_raw.mkdir(parents=True)
    in_rows = [
        {
            "id": "qa_000001",
            "video_id": "002-001",
            "frame_numbers": [100, 104, 108, 128],
            "question": "Is clean mucosa visible?",
            "question_type": "mucosa_visibility",
            "answer": "Yes, clean mucosa is visible.",
        },
        {
            "id": "qa_000001",  # reused ID disambiguated by line number
            "video_id": "002-002",
            "frame_numbers": [200, 204, 225],
            "question": "What tool appears?",
            "question_type": "tool_identification",
            "answer": "   ",
        },
    ]
    out_rows = [
        {
            "id": "qa_000001",
            "video_id": "002-001",
            "frame_numbers": [100, 128],
            "question": "Can you observe clean mucosa?",
            "question_type": "mucosa_visibility",
            "answer": "Yes, clearly visible.",
        }
    ]
    (svq_raw / "in_template.jsonl").write_text(
        "\n".join(json.dumps(r) for r in in_rows) + "\n", encoding="utf-8"
    )
    (svq_raw / "out_template.jsonl").write_text(
        "\n".join(json.dumps(r) for r in out_rows) + "\n", encoding="utf-8"
    )

    # 5. CholecInstanceSeg metadata
    seg_raw = raw_root / "CholecInstanceSeg" / "raw"
    seg_raw.mkdir(parents=True)
    (seg_raw / "cholecinstanceseg_metadata.csv").write_text(
        "Ann_filename,Img_filename_in_source_dataset,Video_ID,Dataset_Split,Source_Dataset,Annotation_Path\n"
        "a.json,000000.png,VID03,test,Cholec80,path/a.json\n"
        "b.json,000001.png,VID92,train,CholecT50,path/b.json\n"
        "c.json,000002.png,VID01,val,Cholecseg8k,path/c.json\n",
        encoding="utf-8",
    )
    return raw_root, splits_path


def test_classify_cholec80_vqa_question() -> None:
    assert classify_cholec80_vqa_question("What is the phase of image?") == "phase_recognition"
    assert classify_cholec80_vqa_question("how many tools are operating?") == "tool_count"
    assert classify_cholec80_vqa_question("is grasper used in calot triangle dissection?") == "tool_in_phase"
    assert classify_cholec80_vqa_question("something else?") == "other"


def test_build_v3_release_end_to_end_and_invariants(tmp_path: Path) -> None:
    raw_root, splits_path = _create_synthetic_v3_root(tmp_path)
    out_dir = tmp_path / "manifests" / "v3.0"
    summary = build_v3_release(
        raw_root=raw_root,
        splits_v1_path=splits_path,
        out_dir=out_dir,
        check_durations=True,
    )

    manifest_path = out_dir / "manifest_vqa_v3.jsonl"
    assert summary["sha256"]["manifest_vqa_v3.jsonl"] == sha256_file(manifest_path)
    assert summary["sha256"]["splits_v1.json"] == sha256_file(splits_path)
    # 4 (cls) + 1 (sent) + 5 (ssg: 3 VID01 + 1 clean + 1 old) + 1 (svq_in) + 1 (svq_out) = 12
    assert summary["total_qa_pairs"] == 12
    assert summary["dropped_invalid_rows"]["total"] == 4
    assert summary["dropped_invalid_rows"]["by_dataset"] == {
        "cholec80_vqa_sent": {"blank_answer": 1, "blank_question": 1},
        "ssg_vqa": {"blank_answer": 1},
        "surgvivqa_in": {"blank_answer": 1},
    }

    splits_v1 = json.loads(splits_path.read_text(encoding="utf-8"))
    stats = validate_v3_jsonl(manifest_path, splits_v1=splits_v1)
    assert stats == {"rows": 12, "surgeries": 3}

    records = [json.loads(line) for line in manifest_path.read_text(encoding="utf-8").splitlines()]
    assert len({r["sample_id"] for r in records}) == 12
    for r in records:
        assert tuple(r.keys()) == MANIFEST_V3_FIELDS
        assert r["question"].strip() and r["answer"].strip()

    # Both VID02_clean and VID02_old share canonical video02 in split='val'
    v2_recs = [r for r in records if r["video_id"] == "video02" and r["dataset"] == "ssg_vqa"]
    assert len(v2_recs) == 2
    assert {r["split"] for r in v2_recs} == {"val"}
    assert any("VID02_clean" in r["sample_id"] for r in v2_recs)
    assert any("VID02_old" in r["sample_id"] for r in v2_recs)

    # SurgViVQA uses max(frame_numbers)=128 -> timestamp_sec=5, routed to ood_test
    svq_recs = [r for r in records if r["domain"] == "surgvivqa_colon"]
    assert len(svq_recs) == 2
    assert {r["split"] for r in svq_recs} == {"ood_test"}
    assert all(r["frame_idx"] == 128 and r["timestamp_sec"] == 5 for r in svq_recs)

    # CholecInstanceSeg inventory
    inv = summary["cholec_instance_seg_inventory"]
    assert inv["total_annotation_files"] == 3
    assert inv["by_source_dataset"] == {"Cholec80": 1, "CholecT50": 1, "Cholecseg8k": 1}
    assert inv["non_cholec80_t50_videos"] == ["VID92"]
    assert inv["cholec80_overlap_videos_count"] == 2  # VID01, VID03


def test_validate_v3_jsonl_catches_leakage_drift_and_blank(tmp_path: Path) -> None:
    splits_v1 = {"train": ["video01"], "val": ["video02"], "test": ["video03"]}
    base = {
        "sample_id": "s1",
        "dataset": "ssg_vqa",
        "video_id": "video01",
        "frame_idx": 25,
        "timestamp_sec": 1,
        "split": "train",
        "domain": "cholec80",
        "img_relpath": "video01/000001.jpg",
        "question": "q?",
        "answer": "a",
        "question_type": "exist",
    }

    p_drift = tmp_path / "drift.jsonl"
    drifted = dict(base, split="val")
    p_drift.write_text(json.dumps(drifted) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="split drift"):
        validate_v3_jsonl(p_drift, splits_v1=splits_v1)

    p_leak = tmp_path / "leak.jsonl"
    r_leak = dict(base, sample_id="s2", video_id="002-001", domain="surgvivqa_colon", split="ood_test")
    r_leak2 = dict(base, sample_id="s3", video_id="002-001", domain="cholec80", split="train")
    p_leak.write_text(json.dumps(r_leak) + "\n" + json.dumps(r_leak2) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="Surgery leakage"):
        validate_v3_jsonl(p_leak, splits_v1=None)

    p_blank = tmp_path / "blank.jsonl"
    p_blank.write_text(json.dumps(dict(base, answer="   ")) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="non-empty string"):
        validate_v3_jsonl(p_blank)


def test_case_locked_rag_index_strict_case_lock_and_causality(tmp_path: Path) -> None:
    def mk(sid: str, vid: str, sec: int, q: str, a: str, split: str = "train") -> dict:
        return {
            "sample_id": sid,
            "dataset": "ssg_vqa",
            "video_id": vid,
            "frame_idx": sec * 25,
            "timestamp_sec": sec,
            "split": split,
            "domain": "cholec80",
            "img_relpath": f"{vid}/{sec:06d}.jpg",
            "question": q,
            "answer": a,
            "question_type": "scene_graph_qa",
        }

    records = [
        mk("r1", "video01", 50, "Is the liver visible?", "Yes, liver is visible."),
        mk("r2", "video01", 100, "Is the cystic_plate visible?", "Yes, cystic_plate seen."),
        mk("r3", "video01", 101, "Is the secret_future_marker clipped?", "Yes, secret_future_marker clipped."),
        mk("r4", "video02", 50, "Is the secret_future_marker clipped?", "Yes, secret_future_marker in other case.", split="val"),
    ]
    jsonl_path = tmp_path / "rag.jsonl"
    jsonl_path.write_text("\n".join(json.dumps(r) for r in records) + "\n", encoding="utf-8")

    idx = CaseLockedRAGIndex.from_jsonl(jsonl_path)
    # Exact keywords exist ONLY in video01@101 (future) and video02@50 (other surgery)
    hits_secret = idx.retrieve("video01", playback_cutoff=100, query="secret_future_marker clipped", top_k=5)
    assert hits_secret == []

    # Boundary timestamp_sec == playback_cutoff IS allowed
    hits_boundary = idx.retrieve("video01", playback_cutoff=100, query="cystic_plate", top_k=5)
    assert [h["sample_id"] for h in hits_boundary] == ["r2"]

    # Recency mode without query never returns future or cross-case records
    hits_recent = idx.retrieve("video01", playback_cutoff=100, query=None, top_k=10)
    assert [h["sample_id"] for h in hits_recent] == ["r2", "r1"]

    # Advance cutoff to 101 -> r3 becomes visible, r4 (video02) stays locked out
    hits_101 = idx.retrieve("video01", playback_cutoff=101, query="secret_future_marker", top_k=5)
    assert [h["sample_id"] for h in hits_101] == ["r3"]

    # Single-video streaming load
    idx_v1 = CaseLockedRAGIndex.from_jsonl(jsonl_path, video_id="video01")
    assert idx_v1.video_ids == ["video01"]
    assert idx_v1.count_for_video("video01", playback_cutoff=100) == 2

    # Guardrail helper raises on leaked video or future timestamp
    with pytest.raises(ValueError, match="Cross-surgery"):
        assert_case_locked_and_causal([records[3]], "video01", 100)
    with pytest.raises(ValueError, match="Future RAG leakage"):
        assert_case_locked_and_causal([records[2]], "video01", 100)


def test_surgical_vqa_dataset_metadata_and_optional_image(tmp_path: Path) -> None:
    raw_root, splits_path = _create_synthetic_v3_root(tmp_path)
    out_dir = tmp_path / "manifests" / "v3.0"
    build_v3_release(raw_root=raw_root, splits_v1_path=splits_path, out_dir=out_dir, check_durations=True)
    manifest_path = out_dir / "manifest_vqa_v3.jsonl"

    ds_meta = SurgicalVQADataset(
        manifest_path,
        cache_root=tmp_path / "cache",
        split="train",
        datasets={"cholec80_vqa_cls"},
        splits_v1_json=splits_path,
        load_image=False,
    )
    assert len(ds_meta) == 3
    item = ds_meta[0]
    assert item["video_id"] == "video01" and item["split"] == "train"
    assert "image" not in item

    # Optional image-loading test (runs in Colab / environments with numpy+PIL)
    np = pytest.importorskip("numpy")
    pil_image = pytest.importorskip("PIL.Image")
    img_path = tmp_path / "cache" / item["img_relpath"]
    img_path.parent.mkdir(parents=True, exist_ok=True)
    pil_image.fromarray(np.zeros((16, 16, 3), dtype=np.uint8)).save(img_path)

    ds_img = SurgicalVQADataset(
        manifest_path,
        cache_root=tmp_path / "cache",
        split="train",
        datasets={"cholec80_vqa_cls"},
        load_image=True,
        return_torch=False,
    )
    assert ds_img[0]["image"].shape == (3, 16, 16)
