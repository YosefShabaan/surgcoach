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
    with av.open(str(videos / "video01.mp4"), "w") as box:
        stream = box.add_stream("mpeg4", rate=25)
        stream.width, stream.height, stream.pix_fmt, stream.bit_rate = 214, 120, "yuv420p", 8_000_000
        for index in range(25 * 24):
            box.mux(stream.encode(av.VideoFrame.from_ndarray(picture(index), format="rgb24")))
        box.mux(stream.encode())
    with zipfile.ZipFile(tmp_path / "t50.zip", "w") as archive:
        for key in range(22):
            data = io.BytesIO()
            Image.fromarray(picture(max(0, key * 25 + shift))).save(data, format="PNG")
            archive.writestr(f"CholecT50/videos/VID01/{key:06d}.png", data.getvalue())
    out = tmp_path / "out.json"
    subprocess.run([sys.executable, "scripts/calibrate_t50_timing.py", "--videos-dir", str(videos), "--t50-zip",
                    str(tmp_path / "t50.zip"), "--out", str(out), "--keys", "5"], cwd=ROOT, check=True)
    result = json.loads(out.read_text())["VID01"]
    assert result["keys"] == 5
    assert result["offset_frames"] == shift
