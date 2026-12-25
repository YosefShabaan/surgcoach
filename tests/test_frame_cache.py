"""Fail-closed behaviour of the 1 FPS frame cache, exercised on small real MP4 files."""
from __future__ import annotations

from fractions import Fraction
import io
import json
import math
from pathlib import Path
import tarfile

import pytest

av = pytest.importorskip("av")
Image = pytest.importorskip("PIL.Image")

from scripts import extract_1fps_cache_v1 as extractor
from surgcoach.data.cache_audit import CACHE_META_NAME, inspect_video_tar, safe_unpack_tar

SIZE = 32
N_FRAMES = 130


def _gray(idx: int) -> int:
    return 28 + (idx * 37) % 200


def _write_mp4(path: Path, n_frames: int = N_FRAMES, pts_ms=lambda i: i * 40, shift: int = 0) -> Path:
    with av.open(str(path), "w") as container:
        stream = container.add_stream("mpeg4", rate=25)
        stream.width, stream.height, stream.pix_fmt = 64, 48, "yuv420p"
        stream.bit_rate = 2_000_000
        stream.codec_context.time_base = Fraction(1, 1000)
        for i in range(n_frames):
            frame = av.VideoFrame.from_image(Image.new("RGB", (64, 48), (_gray(i + shift),) * 3))
            frame.pts, frame.time_base = pts_ms(i), Fraction(1, 1000)
            container.mux(stream.encode(frame))
        container.mux(stream.encode())
    return path


def _extract(mp4: Path, tar: Path, **kwargs) -> int:
    return extractor.extract_video_to_tar(mp4, tar, size=SIZE, **kwargs)


def _meta(tar: Path) -> dict:
    return inspect_video_tar(tar, tar.stem, expected_size=SIZE)["meta"]


def _members(tar: Path) -> list[tuple[tarfile.TarInfo, bytes]]:
    with tarfile.open(tar) as tf:
        return [(m, tf.extractfile(m).read() if m.isfile() else b"") for m in tf.getmembers()]


def _write_tar(tar: Path, members: list[tuple[tarfile.TarInfo, bytes]]) -> None:
    with tarfile.open(tar, "w") as tf:
        for info, data in members:
            info.size = len(data)
            tf.addfile(info, io.BytesIO(data))


@pytest.fixture
def built(tmp_path: Path) -> tuple[Path, Path]:
    mp4 = _write_mp4(tmp_path / "video01.mp4")
    tar = tmp_path / "cache" / "video01.tar"
    assert _extract(mp4, tar, expected_frames=6, expected_decoded_frames=N_FRAMES) == 6
    return mp4, tar


def test_saved_second_shows_source_frame_and_meta(built, tmp_path: Path) -> None:
    _, tar = built
    safe_unpack_tar(tar, tmp_path / "local", expected_size=SIZE)
    for sec in range(6):
        with Image.open(tmp_path / "local" / "video01" / f"{sec:06d}.jpg") as im:
            assert abs(im.getpixel((SIZE // 2, SIZE // 2))[0] - _gray(25 * sec)) <= 8
    meta = _meta(tar)
    assert meta["decoded_frames"] == N_FRAMES
    assert meta["max_time_error_ms"] < 1
    assert (meta["source_width"], meta["source_height"]) == (64, 48)
    assert Fraction(meta["source_fps"]) == 25


def test_resume_skips_and_changed_source_or_settings_rebuild(built) -> None:
    mp4, tar = built
    before = tar.read_bytes()
    assert _extract(mp4, tar) == -1
    assert tar.read_bytes() == before

    old_sha = _meta(tar)["source_sha256"]
    _write_mp4(mp4, shift=1)
    assert _extract(mp4, tar) == 6
    assert _meta(tar)["source_sha256"] != old_sha
    assert _extract(mp4, tar, jpeg_quality=80) == 6


@pytest.mark.parametrize(
    "pts_ms",
    [lambda i: i * 40 + (400 if i >= 60 else 0), lambda i: i * 40 if i < 30 else 1200 + (i - 30) * 50],
    ids=["time_gap", "variable_rate"],
)
def test_non_constant_frame_rate_is_refused(tmp_path: Path, pts_ms) -> None:
    mp4 = _write_mp4(tmp_path / "video01.mp4", pts_ms=pts_ms)
    tar = tmp_path / "cache" / "video01.tar"
    with pytest.raises(ValueError, match=r"video01.*frame index (50|75)\b"):
        _extract(mp4, tar)
    assert list(tar.parent.iterdir()) == []


def test_wrong_expected_count_is_refused_even_on_resume(built) -> None:
    mp4, tar = built
    before = tar.read_bytes()
    with pytest.raises(ValueError, match="decoded 130 frames, expected 131"):
        _extract(mp4, tar, expected_decoded_frames=131)
    # The rejected cache is set aside, so a later unpack cannot use it.
    assert not tar.exists() and tar.with_name("video01.tar.stale").read_bytes() == before


def test_corrupt_jpeg_and_duplicate_member_detected(built, tmp_path: Path) -> None:
    _, tar = built
    assert inspect_video_tar(tar, "video01", expected_size=SIZE, decode_images=True)["status"] == "OK"
    members = _members(tar)
    frame = next((m, d) for m, d in members if m.name.endswith("000002.jpg"))

    bad = tmp_path / "bad" / "video01.tar"
    bad.parent.mkdir()
    _write_tar(bad, [(m, d[:40] if m.name == frame[0].name else d) for m, d in members])
    assert inspect_video_tar(bad, "video01", expected_size=SIZE)["issues"] == ["frame_digest:000002.jpg"]
    info = inspect_video_tar(bad, "video01", expected_size=SIZE, decode_images=True)
    assert info["issues"] == ["corrupt_frame:000002.jpg", "frame_digest:000002.jpg"]

    _write_tar(bad, members + [frame])
    info = inspect_video_tar(bad, "video01", expected_size=SIZE)
    assert "duplicate_member:video01/000002.jpg" in info["issues"]
    with pytest.raises(ValueError, match="Duplicate member"):
        safe_unpack_tar(bad, tmp_path / "local", expected_size=SIZE)


@pytest.mark.parametrize("damage", ["delete", "truncate", "extra", "marker", "new_tar"])
def test_damaged_or_stale_unpacked_folder_is_unpacked_again(built, tmp_path: Path, damage: str) -> None:
    mp4, tar = built
    root = tmp_path / "local"
    folder = root / "video01"
    assert safe_unpack_tar(tar, root, expected_size=SIZE)["status"] == "UNPACKED_VERIFIED"
    assert safe_unpack_tar(tar, root, expected_size=SIZE)["status"] == "SKIPPED_VERIFIED"

    if damage == "delete":
        (folder / "000003.jpg").unlink()
    elif damage == "truncate":
        (folder / "000003.jpg").write_bytes(b"")
    elif damage == "extra":
        (folder / "000006.jpg").write_bytes(b"x")
    elif damage == "marker":
        (folder / "_unpack_ok.json").write_text("{")
    else:
        _write_mp4(mp4, shift=1)
        _extract(mp4, tar)

    assert safe_unpack_tar(tar, root, expected_size=SIZE)["status"] == "UNPACKED_VERIFIED"
    assert sorted(p.name for p in folder.glob("*.jpg")) == [f"{i:06d}.jpg" for i in range(6)]
    assert all(p.stat().st_size for p in folder.glob("*.jpg"))


@pytest.mark.parametrize("name,link", [("video01/../escape.txt", False), ("video01/link", True)])
def test_traversal_and_symlink_members_refused(built, tmp_path: Path, name: str, link: bool) -> None:
    _, tar = built
    info = tarfile.TarInfo(name)
    if link:
        info.type, info.linkname = tarfile.SYMTYPE, "/etc/passwd"
    _write_tar(tar, _members(tar) + [(info, b"")])
    assert inspect_video_tar(tar, "video01", expected_size=SIZE)["status"] == "CORRUPT_TAR"
    with pytest.raises(ValueError, match="Unsafe tar member|Path traversal"):
        safe_unpack_tar(tar, tmp_path / "local", expected_size=SIZE)


def test_main_continues_after_failures_and_writes_report(tmp_path: Path) -> None:
    videos = tmp_path / "videos"
    videos.mkdir()
    (videos / "video01.mp4").write_bytes(b"not an mp4")
    for vid in ("video02", "video03"):
        _write_mp4(videos / f"{vid}.mp4")
    counts = tmp_path / "counts.csv"
    counts.write_text("video_id,decoded_frames\nvideo01,130\nvideo02,130\n")
    report = tmp_path / "report.json"
    argv = [
        "--videos-dir", str(videos), "--cache-root", str(tmp_path / "cache"), "--size", str(SIZE),
        "--expected-counts", str(counts), "--report", str(report),
    ]

    with pytest.raises(SystemExit) as exit_info:
        extractor.main(argv)
    assert exit_info.value.code == 1
    result = json.loads(report.read_text())["videos"]
    assert {v: e["status"] for v, e in result.items()} == {
        "video01": "failed", "video02": "packed", "video03": "failed",
    }
    assert result["video01"]["error"] and "missing from" in result["video03"]["error"]
    assert result["video02"]["frames"] == math.ceil(130 / 25)
    assert result["video02"]["tar_bytes"] == (tmp_path / "cache" / "video02.tar").stat().st_size

    extractor.main(argv + ["--only", "video02"])
    result = json.loads(report.read_text())["videos"]
    assert list(result) == ["video02"]
    assert (result["video02"]["status"], result["video02"]["frames"]) == ("skipped", 6)

    counts.write_text("video_id,decoded_frames\nvideo02,130\nvideo09,130\n")
    with pytest.raises(SystemExit):
        extractor.main(argv)
    assert "not found" in json.loads(report.read_text())["videos"]["video09"]["error"]


def test_interrupted_temp_files_never_count_as_cache(built, monkeypatch) -> None:
    mp4, tar = built
    leftover = tar.parent / ".video02.tar.abc.tmp"
    leftover.write_bytes(tar.read_bytes())
    mp4_2 = _write_mp4(tar.parent.parent / "video02.mp4")
    assert _extract(mp4_2, tar.parent / "video02.tar") == 6  # built, not skipped
    leftover.unlink()

    def interrupt(*args, **kwargs):
        raise KeyboardInterrupt

    monkeypatch.setattr(extractor.os, "replace", interrupt)
    target = tar.parent / "other" / "video01.tar"
    with pytest.raises(KeyboardInterrupt):
        _extract(mp4, target)
    assert list(target.parent.iterdir()) == []
    assert CACHE_META_NAME in "".join(m.name for m, _ in _members(tar))


def test_a_bit_change_is_found_everywhere(built, tmp_path: Path) -> None:
    mp4, tar = built
    safe_unpack_tar(tar, tmp_path / "local", expected_size=SIZE)
    frame = tmp_path / "local" / "video01" / "000003.jpg"
    good = frame.read_bytes()
    flipped = good[:-40] + bytes([good[-40] ^ 1]) + good[-39:]
    frame.write_bytes(flipped)
    assert safe_unpack_tar(tar, tmp_path / "local", expected_size=SIZE)["status"] == "UNPACKED_VERIFIED"
    assert frame.read_bytes() == good

    _write_tar(tar, [(m, flipped if m.name.endswith("000003.jpg") else d) for m, d in _members(tar)])
    assert inspect_video_tar(tar, "video01", expected_size=SIZE)["issues"] == ["frame_digest:000003.jpg"]
    with pytest.raises(ValueError, match="recorded digests"):
        safe_unpack_tar(tar, tmp_path / "other", expected_size=SIZE)
    # Resume repairs it instead of keeping it.
    assert _extract(mp4, tar) == 6 and _extract(mp4, tar) == -1


def test_a_rejected_cache_is_not_left_unpacked(built, tmp_path: Path) -> None:
    mp4, tar = built
    local = tmp_path / "local"
    extractor.unpack_tars_to_local(tar.parent, local, expected_size=SIZE)
    assert (local / "video01").is_dir()
    with pytest.raises(ValueError):
        _extract(mp4, tar, expected_decoded_frames=131)
    extractor.unpack_tars_to_local(tar.parent, local, expected_size=SIZE)
    assert not (local / "video01").exists()
