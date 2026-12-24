"""The review package must hide grades, keep the splits apart and show the right seconds."""
import csv
import json
import subprocess
import sys

import pytest

np = pytest.importorskip("numpy")
av = pytest.importorskip("av")
Image = pytest.importorskip("PIL.Image")


def test_the_package_is_blind_and_split(tmp_path):
    weak, v11, videos, out = (tmp_path / n for n in ("weak", "v11", "videos", "out"))
    for folder in (weak, v11, videos):
        folder.mkdir()
    rows = [("s1", "video02", "train", 5, 9, 2), ("s2", "video02", "train", 8, 14, 1), ("s3", "video01", "val", 3, 5, 0)]
    (weak / "review_worklist.csv").write_text("segment_id,video_id,split,status,reason\n" + "".join(
        f"{s},{v},{p},review,overlapping_segment\n" for s, v, p, *_ in rows))
    (v11 / "segment_ledger_v1_1.csv").write_text("segment_id,start_sec,end_sec,two_structures\n" + "".join(
        f"{s},{a},{b},{g}\n" for s, _, _, a, b, g in rows))
    (v11 / "surgery_decisions_v1_1.csv").write_text("video_id,duration_sec\nvideo01,20\nvideo02,20\n")
    for name in ("video01", "video02"):
        with av.open(str(videos / f"{name}.mp4"), "w") as box:
            stream = box.add_stream("mpeg4", rate=25)
            stream.width, stream.height, stream.pix_fmt = 64, 48, "yuv420p"
            for index in range(500):  # Brightness tells the second.
                box.mux(stream.encode(av.VideoFrame.from_ndarray(np.full((48, 64, 3), 10 * (index // 25) + 20, np.uint8), format="rgb24")))
            box.mux(stream.encode())
    command = [sys.executable, "-m", "scripts.build_review_package", "--weak-dir", str(weak), "--v1-1-dir", str(v11), "--videos-dir", str(videos)]
    subprocess.run([*command, "--out-dir", str(out)], check=True)
    assert json.loads((out / "package.json").read_text())["segments"] == {"train": 2, "val": 1}
    for split in ("train", "val"):
        text = (out / split / "index.html").read_text() + (out / split / "decisions_blank.csv").read_text()
        assert "video0" not in text and "s1" not in text and "s3" not in text and "published grade" in text
        with (out / split / "decisions_blank.csv").open() as handle:
            assert all(r["two_structures"] == r["visibility"] == "" for r in csv.DictReader(handle))
    shown = {int(p.stem[-6:]) for p in (out / "val/frames").glob("*.jpg")}
    assert shown == {1, 3, 4, 5, 7, 10, 15}
    for path in (out / "train/frames").glob("*.jpg"):
        assert abs(int(np.asarray(Image.open(path)).mean()) - (10 * int(path.stem[-6:]) + 20)) <= 4
    (weak / "review_worklist.csv").write_text("segment_id,video_id,split,reason\ns1,video04,test,overlapping_segment\n")
    assert subprocess.run([*command, "--out-dir", str(tmp_path / "no")]).returncode
    (weak / "review_worklist.csv").write_text("segment_id,video_id,split,reason\ns1,video15,train,overlapping_segment\n")
    assert subprocess.run([*command, "--out-dir", str(tmp_path / "held")]).returncode
    # Another work list never continues in the same folder. One without validation segments is fine elsewhere.
    (weak / "review_worklist.csv").write_text("segment_id,video_id,split,reason\ns1,video02,train,overlapping_segment\n")
    assert subprocess.run([*command, "--out-dir", str(out)]).returncode
    subprocess.run([*command, "--out-dir", str(tmp_path / "one")], check=True)
