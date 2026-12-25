"""The timing script must find a known frame shift between a video and its images."""
from __future__ import annotations

import io
import json
import subprocess
import sys
import zipfile

import numpy as np
import pytest

av = pytest.importorskip("av")
from PIL import Image  # noqa: E402

ROOT = __import__("pathlib").Path(__file__).resolve().parents[1]
ENV = {**__import__("os").environ, "PYTHONPATH": f"{ROOT}:{ROOT / 'src'}"}


def picture(index: int) -> np.ndarray:
    """A bright block that moves two pixels per frame, on a plain background."""
    frame = np.full((120, 214, 3), 40, dtype=np.uint8)
    left = (index * 2) % 180
    frame[30:90, left:left + 30] = 220
    return frame


@pytest.mark.parametrize("shift", [-1, 0, 2])
def test_known_shift_is_found(tmp_path, shift):
    videos = tmp_path / "videos"
    videos.mkdir()
    with av.open(str(videos / "video02.mp4"), "w") as box:
        stream = box.add_stream("mpeg4", rate=25)
        stream.width, stream.height, stream.pix_fmt, stream.bit_rate = 214, 120, "yuv420p", 8_000_000
        for index in range(25 * 24):
            box.mux(stream.encode(av.VideoFrame.from_ndarray(picture(index), format="rgb24")))
        box.mux(stream.encode())
    with zipfile.ZipFile(tmp_path / "t50.zip", "w") as archive:
        for key in range(22):
            data = io.BytesIO()
            Image.fromarray(picture(max(0, key * 25 + shift))).save(data, format="PNG")
            archive.writestr(f"CholecT50/videos/VID02/{key:06d}.png", data.getvalue())
    out = tmp_path / "out.json"
    subprocess.run([sys.executable, "scripts/audits/calibrate_t50_timing.py", "--videos-dir", str(videos), "--t50-zip",
                    str(tmp_path / "t50.zip"), "--out", str(out), "--keys", "5"], cwd=ROOT, check=True, env=ENV)
    result = json.loads(out.read_text())["recordings"]["VID02"]
    assert result["keys"] == 5
    assert result["offset_frames"] == shift


@pytest.mark.parametrize("name", ["VID01", "VID04", "VID15", "VID56", "VID92", "VID02,VID04"])
def test_only_training_recordings_can_be_named(tmp_path, name):
    # The media paths do not exist, so reaching them would be another error.
    run = subprocess.run([sys.executable, "scripts/audits/calibrate_t50_timing.py", "--videos-dir", "absent", "--t50-zip", "absent.zip",
                          "--out", str(tmp_path / "o.json"), "--only", name], cwd=ROOT, env=ENV, capture_output=True, text=True)
    assert run.returncode and "Nothing was opened" in run.stderr


@pytest.mark.parametrize("old", [{"VID01": {}}, {"population": "train", "split_sha256": "x", "recordings": {}}, "mixed"])
def test_a_report_from_an_open_run_is_not_resumed(tmp_path, old):
    from surgcoach.data.splits import SPLIT_SHA256
    if old == "mixed":
        old = {"population": "train", "split_sha256": SPLIT_SHA256, "keys_asked": 12, "recordings": {"VID02": {}, "VID04": {}}}
    out = tmp_path / "o.json"
    out.write_text(json.dumps(old))
    run = subprocess.run([sys.executable, "scripts/audits/calibrate_t50_timing.py", "--videos-dir", "absent", "--t50-zip", "absent.zip",
                          "--out", str(out)], cwd=ROOT, env=ENV, capture_output=True, text=True)
    assert run.returncode and "training-only" in run.stderr and json.loads(out.read_text()) == old


def test_an_unnamed_run_skips_sealed_recordings(tmp_path):
    (tmp_path / "videos").mkdir()
    for name in ("video01", "video04", "video15"):
        (tmp_path / "videos" / f"{name}.mp4").write_bytes(b"not a video")  # Opening one would fail.
    with zipfile.ZipFile(tmp_path / "t50.zip", "w") as archive:
        for vid in ("VID01", "VID04", "VID15"):
            for key in range(20):
                archive.writestr(f"CholecT50/videos/{vid}/{key:06d}.png", b"not an image")
    subprocess.run([sys.executable, "scripts/audits/calibrate_t50_timing.py", "--videos-dir", str(tmp_path / "videos"), "--t50-zip",
                    str(tmp_path / "t50.zip"), "--out", str(tmp_path / "o.json")], cwd=ROOT, env=ENV, check=True)
