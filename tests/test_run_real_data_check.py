"""The full real-data run, exercised on small artificial recordings."""
from fractions import Fraction
import json

import numpy as np
import pytest

av = pytest.importorskip("av")
pytest.importorskip("torch")

from scripts.build_v1_weak_candidate import build
from scripts import run_real_data_check as check
from scripts.run_real_data_check import compare_with_source, frame_counts, parser, run
from surgcoach.data.io_safety import sha256_file
from tests.test_weak_labels import release


def movie(path, frames, seed, shift=0, still=False):
    rng = np.random.default_rng(seed)
    with av.open(str(path), "w") as container:
        stream = container.add_stream("mpeg4", rate=25)
        stream.width, stream.height, stream.pix_fmt, stream.bit_rate = 64, 48, "yuv420p", 4_000_000
        # Large blocks keep some of their brightness, so each frame differs a little from the next.
        steps = rng.integers(-14, 15, (frames + 60, 3, 4, 3)).cumsum(axis=0)
        for i in range(frames):
            picture = 128 + (0 if still else 1) * (np.abs((steps[i + 30 + shift] % 200) - 100) - 50)
            blocks = picture.astype(np.uint8).repeat(16, 0).repeat(16, 1)
            frame = av.VideoFrame.from_ndarray(blocks, format="rgb24")
            frame.pts, frame.time_base = i, Fraction(1, 25)
            container.mux(stream.encode(frame))
        container.mux(stream.encode())


@pytest.fixture
def setup(tmp_path):
    v11, split, kw = release(tmp_path)
    build(v11, split, tmp_path / "weak", **kw)
    raw = tmp_path / "raw" / "Cholec80"
    (raw / "videos").mkdir(parents=True)
    (raw / "phase_annotations").mkdir()
    for number, video in enumerate(("video01", "video02", "video03")):
        frames = 25 * 46 + number
        movie(raw / "videos" / f"{video}.mp4", frames, number)
        (raw / "phase_annotations" / f"{video}-phase.txt").write_text("Frame\tPhase\n" + "0\tx\n" * frames)
    args = parser().parse_args(["--raw-root", str(raw.parent), "--v1-1-dir", str(v11), "--weak-dir", str(tmp_path / "weak"),
                                "--splits-v1", str(split), "--out-dir", str(tmp_path / "out"), "--work-dir",
                                str(tmp_path / "work"), "--stage", "all", "--batches", "2"])
    args.split_sha256 = sha256_file(split)
    return args


def test_the_whole_run_passes_and_resumes(setup):
    steps = run(setup)["steps"]
    assert steps["smoke"]["parity"]["status"] == "OK" and steps["smoke"]["max_time_error_ms"] < 1
    assert steps["cache"]["images"] == 46 + 47 + 47 and steps["cache"]["status"] == "READY"
    assert steps["v1_loader"]["train"]["rows"] == 9 and steps["v1_loader"]["val"]["rows"] == 4
    assert set(steps["v1_loader"]) == {"train", "val"}
    text = (setup.out_dir / "real_data_report.json").read_text()
    assert "video0" not in text and str(setup.raw_root) not in text
    run(setup)
    assert {v["status"] for v in json.loads((setup.out_dir / "cache_report.json").read_text())["videos"].values()} == {"skipped"}


def test_smoke_stops_after_one_recording(setup):
    setup.stage = "smoke"
    assert "cache" not in run(setup)["steps"]
    assert len(list((setup.out_dir / "cache_1fps_v1_tars").glob("*.tar"))) == 1


@pytest.mark.parametrize("shift", [1, 5, 25, -25])
def test_a_shifted_cache_stops_the_run(setup, tmp_path, monkeypatch, shift):
    real = check.extract_video_to_tar

    def shifted(source, tar, **kw):
        other = tmp_path / "shifted" / source.name
        other.parent.mkdir(exist_ok=True)
        movie(other, kw["expected_decoded_frames"], int(source.stem[-2:]) - 1, shift)
        return real(other, tar, **kw)
    monkeypatch.setattr(check, "extract_video_to_tar", shifted)
    with pytest.raises(ValueError, match="MISMATCH"):
        run(setup)
    assert not (setup.out_dir / "cache_report.json").exists()


def test_a_still_recording_proves_nothing(setup, tmp_path):
    source = tmp_path / "video09.mp4"
    movie(source, 25 * 12, 0, still=True)
    check.extract_video_to_tar(source, tmp_path / "video09.tar")
    check.safe_unpack_tar(tmp_path / "video09.tar", tmp_path / "c")
    assert compare_with_source(source, tmp_path / "c" / "video09", [2, 4, 6, 8])["status"] == "INCONCLUSIVE"


def test_low_space_stops_a_new_run_but_not_a_finished_one(setup, monkeypatch):
    from collections import namedtuple
    full = lambda _: namedtuple("usage", "total used free")(10, 0, 10)
    monkeypatch.setattr(check.shutil, "disk_usage", full)
    with pytest.raises(ValueError, match="enough space"):
        run(setup)
    monkeypatch.undo()
    run(setup)
    monkeypatch.setattr(check.shutil, "disk_usage", full)
    assert run(setup)["steps"]["cache"]["status"] == "READY"


@pytest.mark.parametrize("change", ["held", "test", "count", "missing", "raw"])
def test_the_run_stops_on_wrong_input(setup, change):
    phases = setup.raw_root / "Cholec80" / "phase_annotations"
    if change in ("held", "test"):
        setup.video = "video15" if change == "held" else "video03"
    elif change == "count":
        path = phases / "video01-phase.txt"
        path.write_text(path.read_text() + "0\tx\n")
    elif change == "missing":
        (phases / "video02-phase.txt").unlink()
    else:
        setup.out_dir = setup.raw_root / "out"
    with pytest.raises(ValueError):
        run(setup)


def test_held_recordings_have_one_extra_phase_row(tmp_path):
    for video in ("video15", "video01"):
        (tmp_path / f"{video}-phase.txt").write_text("Frame\tPhase\n" + "0\tx\n" * 10)
    assert frame_counts(tmp_path) == {"video01": 10, "video15": 9}
