"""The small CholecT50 cache: allowed recordings only, same keys, blank images named, usable by the triplet view."""
import io
import subprocess
import sys
import zipfile

import pytest

pytest.importorskip("torch")
Image = pytest.importorskip("PIL.Image")

from scripts import build_t50_cache
from scripts.run_real_task_check import missing_media
from surgcoach.data.cache_audit import inspect_video_tar
from surgcoach.data.task_views import TaskViewDataset
from tests.test_task_views import triplet_row, write_view


def make_zip(path, names, keys=range(4), step=40):
    with zipfile.ZipFile(path, "w") as archive:
        for vid in names:
            for key in keys:
                data = io.BytesIO()
                Image.new("RGB", (64, 36), (0 if key == 1 else step * key + 60,) * 3).save(data, "PNG")
                archive.writestr(f"CholecT50/videos/{vid}/{key:06d}.png", data.getvalue())


def test_the_small_cache_serves_the_same_labels(tmp_path):
    source = tmp_path / "t50.zip"
    make_zip(source, ["VID02", "VID01", "VID04", "VID15", "VID56", "VID92"])
    root = tmp_path / "local"
    subprocess.run([sys.executable, "-m", "scripts.build_t50_cache", "--t50-zip", str(source), "--out-dir", str(tmp_path / "tars"),
                    "--unpack-to", str(root), "--workers", "1"], check=True)
    # Test, held and quarantined recordings are never read.
    assert sorted(p.stem for p in (tmp_path / "tars").glob("*.tar")) == ["VID01", "VID02"]
    meta = inspect_video_tar(tmp_path / "tars/VID02.tar", "VID02")["meta"]
    assert meta["blank_images"] == ["000001.jpg"] and meta["source_sizes"] == [[64, 36]]
    assert list(build_t50_cache.members(zipfile.ZipFile(source).namelist(), extra=True)) == ["VID92"]
    row = {**triplet_row(3), "video_id": "video02", "media_ref": "CholecT50/videos/VID02/000003.png"}
    data = TaskViewDataset(write_view(tmp_path / "v", [row]), root, "train", window=3)
    assert missing_media(data) == 0
    sample = data[0]
    assert sample["history_mask"].tolist() == [False, True, True]  # Second 1 is blank.
    assert [round(float(f.max()) * 255) for f in sample["image"]] == [0, 140, 180]


def test_a_gap_in_the_keys_is_refused(tmp_path):
    make_zip(tmp_path / "t50.zip", ["VID02"], keys=(0, 2))
    with zipfile.ZipFile(tmp_path / "t50.zip") as archive, pytest.raises(ValueError, match="keys"):
        build_t50_cache.members(archive.namelist())


def test_swapped_images_and_changed_sources_are_noticed(tmp_path):
    import shutil
    from surgcoach.data.cache_audit import safe_unpack_tar
    source, tars, images = tmp_path / "t50.zip", tmp_path / "tars", tmp_path / "root/CholecT50/videos"
    tars.mkdir()
    make_zip(source, ["VID02", "VID03"])
    names = {v: [f"CholecT50/videos/{v}/{k:06d}.png" for k in range(4)] for v in ("VID02", "VID03")}
    for vid, listed in names.items():
        build_t50_cache.pack((str(source), vid, listed, str(tars)))
        safe_unpack_tar(tars / f"{vid}.tar", images)
    row = {**triplet_row(3), "video_id": "video02", "media_ref": "CholecT50/videos/VID02/000003.png"}
    data = TaskViewDataset(write_view(tmp_path / "v", [row]), tmp_path / "root", "train", window=2)
    data[0]
    shutil.copyfile(images / "VID02/000002.jpg", images / "VID02/000003.jpg")
    with pytest.raises(ValueError, match="not the image"):
        data[0]
    shutil.rmtree(images / "VID02")
    shutil.copytree(images / "VID03", images / "VID02")  # A whole folder of another recording.
    with pytest.raises(ValueError, match="belongs to VID03"):
        TaskViewDataset(tmp_path / "v/view_triplets.csv", tmp_path / "root", "train")
    shutil.copyfile(tars / "VID03.tar", tmp_path / "VID02.tar")
    with pytest.raises(ValueError):
        safe_unpack_tar(tmp_path / "VID02.tar", tmp_path / "x")
    before = (tars / "VID02.tar").read_bytes()
    make_zip(source, ["VID02"], keys=range(4), step=10)
    build_t50_cache.pack((str(source), "VID02", names["VID02"], str(tars)))
    assert (tars / "VID02.tar").read_bytes() != before  # The source changed, so the archive was made again.


def test_a_zip_dataset_can_start_workers_after_a_read(tmp_path):
    import pickle
    make_zip(tmp_path / "t50.zip", ["VID02"])
    row = {**triplet_row(3), "video_id": "video02", "media_ref": "CholecT50/videos/VID02/000003.png"}
    data = TaskViewDataset(write_view(tmp_path / "v", [row]), tmp_path / "t50.zip", "train", window=1)
    first = data[0]["image"]
    assert (pickle.loads(pickle.dumps(data))[0]["image"] == first).all()
