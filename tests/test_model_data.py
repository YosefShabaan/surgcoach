"""The model-team package holds exactly the released files, and so does the local copy."""
import io
import json
import shutil
import tarfile

import pytest

torch = pytest.importorskip("torch")
Image = pytest.importorskip("PIL.Image")

from scripts import build_model_data as builder
from surgcoach.data import model_data as md
from surgcoach.data.io_safety import sha256_bytes, sha256_file
from surgcoach.data.splits import frozen_split_of
from tests.test_task_views import phase_row, triplet_row, write_view

TARGETS = {"phase": "2", "tools": "1;0;0;0;0;0;1", "action": "4"}


def make_tar(path, video, images=4):
    path.parent.mkdir(parents=True, exist_ok=True)
    files = {}
    for k in range(images):
        data = io.BytesIO()
        Image.new("RGB", (256, 256), (40 * k + 40,) * 3).save(data, "JPEG")
        files[f"{k:06d}.jpg"] = data.getvalue()
    meta = {"video_id": video, "saved_frames": images, "image_size": 256, "blank_images": [],
            "frame_sha256": {n: sha256_bytes(d) for n, d in files.items()}}
    with tarfile.open(path, "w") as tar:
        for name, data in {**files, "_cache_meta.json": json.dumps(meta).encode()}.items():
            info = tarfile.TarInfo(f"{video}/{name}")
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))


@pytest.fixture
def release(tmp_path, monkeypatch):
    """A private folder with extra material in it, and the package that was built from it."""
    monkeypatch.setattr(md, "archives", lambda: {"cholec80": ("video01", "video02"), "cholect50": ("VID01", "VID02")})
    root, package = tmp_path / "private", tmp_path / "package"
    for video, split in (("01", "val"), ("02", "train"), ("04", "test"), ("15", "held")):
        make_tar(root / f"cache_1fps_v1_tars/video{video}.tar", f"video{video}")
        make_tar(root / f"cache_t50_256_tars/VID{video}.tar", f"VID{video}")
    views = root / "v2.1-views-r2"
    for task, target in TARGETS.items():
        write_view(views, [phase_row(3, task=task, target=target, video_id=v, split=s, media_ref=f"{v}/000003.jpg")
                           for v, s in (("video01", "val"), ("video02", "train"))])
    write_view(views, [{**triplet_row(3), "video_id": f"video{n}", "split": s, "media_ref": f"CholecT50/videos/VID{n}/000003.png"}
                       for n, s in (("01", "val"), ("02", "train"))])
    (views / "with_test_rows.csv").write_text("task,split\nphase,test\n")  # The defect: this file used to be delivered.
    listed = {f"{p.parent.name}/{p.name}": {"sha256": sha256_file(p)} for p in root.rglob("*") if p.is_file()}
    (root / "release_manifest.json").write_text(json.dumps({"files": listed}))
    monkeypatch.setattr(builder, "SUMMARY", tmp_path / "committed_summary.json")
    shutil.copyfile(views / "views_summary.json", builder.SUMMARY)
    builder.build(root, package, sha256_file(root / "release_manifest.json"))
    monkeypatch.setattr(md, "TRUSTED_LIST", tmp_path / "committed.json")
    shutil.copyfile(package / md.LIST_NAME, md.TRUSTED_LIST)
    return root, package, tmp_path / "local"


def test_names_come_from_the_frozen_split():
    split_of, images = frozen_split_of(), md.archives()
    assert len(images["cholec80"]) == 62 and len(images["cholect50"]) == 36 and len(md.package_names()) == 103
    assert {split_of[v] for v in images["cholec80"]} == {"train", "val"}
    assert not {"video15", "video37"} & set(images["cholec80"]) and "VID56" not in images["cholect50"]


def test_the_committed_list_is_complete():
    assert sum(e.get("images", 0) for e in md.trusted_list().values()) == 145229 + 72493


def test_only_released_files_travel_and_every_task_opens(release):
    _, package, local = release
    names = md.files_below(package)
    assert "tables/with_test_rows.csv" not in names and not any(x in n for n in names for x in ("04", "15"))
    assert md.prepare(package, local) == {"tables": 5, "recordings": 4, "images": 16, "not_checked": 0}
    assert md.prepare(package, local) == {"tables": 5, "recordings": 4, "images": 16, "not_checked": 0}  # A second run is safe.
    for task in md.TASKS:
        for split in ("train", "val"):
            sample = md.open_task(local, task, split, window=3)[0]
            assert sample["image"].shape == (3, 3, 256, 256) and sample["history_mask"].all()
    with pytest.raises(ValueError, match="sealed"):
        md.open_task(local, "phase", "test")


@pytest.mark.parametrize("name", ["tables/extra.csv", "cholec80/video04.tar", "cholec80/video02.tar.part", "notes.txt"])
def test_an_unexpected_file_in_the_package_is_refused(release, name):
    _, package, local = release
    (package / name).write_text("task,split\nphase,test\n")
    with pytest.raises(ValueError, match="do not belong"):
        md.prepare(package, local)
    assert not local.exists()
    # A new list that names the file does not make it trusted.
    listed = json.loads(md.TRUSTED_LIST.read_text())
    listed["files"][name] = {"sha256": sha256_file(package / name), "bytes": 1}
    for path in (md.TRUSTED_LIST, package / md.LIST_NAME):
        path.write_text(json.dumps(listed))
    with pytest.raises(ValueError, match="do not belong"):
        md.prepare(package, local)


@pytest.mark.parametrize("name", ["images/cholec80/video04/000000.jpg", "images/cholec80/video02/000009.jpg",
                                  "images/cholec80/stray.jpg", "tables/view_cvs.csv", "old.json"])
@pytest.mark.parametrize("before", [True, False])
def test_a_stale_local_file_is_refused_and_kept(release, name, before):
    _, package, local = release
    if not before:
        md.prepare(package, local)
    stale = local / md.VERSION / name
    stale.parent.mkdir(parents=True, exist_ok=True)
    stale.write_bytes(b"old")
    with pytest.raises(ValueError, match="do not belong|not the released|not a finished copy"):
        md.prepare(package, local)
    assert stale.read_bytes() == b"old"


def test_changed_missing_and_linked_files_are_refused(release):
    _, package, local = release
    md.prepare(package, local, ["tools"])
    assert not (local / md.VERSION / "images/cholect50").exists()
    image = local / md.VERSION / "images/cholec80/video02/000001.jpg"
    good = image.read_bytes()
    image.write_bytes(good + b"x")
    with pytest.raises(ValueError, match="not the released image"):
        md.check_local(local, ["tools"])
    image.unlink()
    with pytest.raises(FileNotFoundError):
        md.check_local(local, ["tools"])
    image.symlink_to(package / "README.md")
    with pytest.raises(ValueError, match="link"):
        md.check_local(local, ["tools"])
    with pytest.raises(ValueError, match="link"):
        md.open_task(local, "tools", "train")
    image.unlink()
    image.write_bytes(good)
    table = local / md.VERSION / "tables/view_tools.csv"
    table.write_text(table.read_text() + "\n")
    with pytest.raises(ValueError, match="released table"):
        md.open_task(local, "tools", "train")
    with (package / "cholec80/video01.tar").open("ab") as handle:
        handle.write(b"x")
    with pytest.raises(ValueError, match="not the released file"):
        md.prepare(package, local.parent / "other")
    (package / "cholec80/video01.tar").unlink()
    with pytest.raises(FileNotFoundError):
        md.prepare(package, local.parent / "other")


def test_the_builder_needs_the_audited_sources(release, tmp_path):
    root, _, _ = release
    with pytest.raises(ValueError, match="audited"):
        builder.build(root, tmp_path / "p2")
    digest = sha256_file(root / "release_manifest.json")
    with pytest.raises(ValueError):  # Never inside the private folder.
        builder.build(root, root / "package", digest)
    make_tar(root / "cache_1fps_v1_tars/video02.tar", "video02", images=5)
    with pytest.raises(ValueError, match="audited file"):
        builder.build(root, tmp_path / "p3", digest)
    table = root / "v2.1-views-r2/view_phase.csv"
    table.write_text(table.read_text().replace(",train,", ",test,"))
    with pytest.raises(ValueError):
        builder.build(root, tmp_path / "p4", digest)


def test_a_task_opens_only_from_the_released_images(release):
    """Found in review: a deleted past image and a changed image list were accepted after the copy."""
    _, package, local = release
    with pytest.raises(FileNotFoundError, match="Prepare this task first"):
        md.open_task(local, "phase", "train")
    md.prepare(package, local)
    folder = local / md.VERSION / "images/cholec80/video02"
    image, meta = folder / "000002.jpg", folder / "_cache_meta.json"
    good, listed = image.read_bytes(), meta.read_text()
    image.unlink()
    with pytest.raises(FileNotFoundError, match="Delete .*video02 and prepare"):
        md.open_task(local, "phase", "train")
    other = (folder / "000001.jpg").read_bytes()
    image.write_bytes(other)  # The wrong picture, with a list that agrees.
    changed = json.loads(listed)
    changed["frame_sha256"]["000002.jpg"] = sha256_file(image)
    meta.write_text(json.dumps(changed))
    with pytest.raises(ValueError, match="image list is not the released one"):
        md.open_task(local, "phase", "train")
    meta.write_text(listed)
    data = md.open_task(local, "phase", "train")  # Names agree. The loader reads the bytes and stops.
    with pytest.raises(ValueError):
        [data[i] for i in range(len(data))]
    image.write_bytes(good)
    assert len(md.open_task(local, "phase", "train")) == len(data)


REAL_SYSTEM_FILES = {".DS_Store": b"\x00\x00\x00\x01Bud1" + bytes(20), "Thumbs.db": b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + bytes(20),
                     "desktop.ini": b"[.ShellClassInfo]\r\nIconResource=C:\\x.ico,0\r\n", "._video01.tar": b"\x00\x05\x16\x07" + bytes(20)}


def test_real_system_files_do_not_stop_a_user_but_never_belong_to_the_package(release):
    _, package, local = release
    for name, data in REAL_SYSTEM_FILES.items():
        (package / "cholec80" / name).write_bytes(data)
    md.prepare(package, local)
    assert not [p for p in local.rglob("*") if p.name in REAL_SYSTEM_FILES]
    (local / md.VERSION / "images/cholec80/video02/.DS_Store").write_bytes(REAL_SYSTEM_FILES[".DS_Store"])
    md.check_local(local)
    with pytest.raises(ValueError, match="do not belong"):  # The full check of what is given to others is strict.
        md.check_package(package)


@pytest.mark.parametrize("name, data", [
    ("._old.csv", b"task,split\nphase,test\n"),  # Found in review.
    ("._view_phase.csv", b"task,split\nphase,test\n"), ("._old.csv", REAL_SYSTEM_FILES["._video01.tar"]),
    (".DS_Store", b"task,split\nphase,test\n"), ("Thumbs.db", b"phase,test\n"), ("desktop.ini", b"task,split\nphase,test\n"),
    ("desktop.ini", b"[x]\nphase,test\n"), (".hidden.csv", b"x"), (".DS_Store", REAL_SYSTEM_FILES[".DS_Store"] + bytes(1_000_000))])
def test_data_cannot_hide_behind_a_system_name(release, name, data):
    _, package, local = release
    (package / "tables" / name).write_bytes(data)
    with pytest.raises(ValueError, match="do not belong"):
        md.prepare(package, local)
    (package / "tables" / name).unlink()
    md.prepare(package, local)
    (local / md.VERSION / "tables" / name).write_bytes(data)
    with pytest.raises(ValueError, match="do not belong"):
        md.check_local(local)


def test_a_full_check_reads_what_a_task_check_leaves_out(release):
    """Found in review: preparing triplets said nothing about a damaged Cholec80 image."""
    _, package, local = release
    md.prepare(package, local)
    image = local / md.VERSION / "images/cholec80/video02/000001.jpg"
    good = image.read_bytes()
    image.write_bytes(good + b"x")
    assert md.prepare(package, local, ["triplets"])["not_checked"] == 2  # It says what it did not read.
    with pytest.raises(ValueError, match="not the released image"):
        md.prepare(package, local, ["triplets"], full=True)
    data = md.open_task(local, "phase", "train")
    with pytest.raises(ValueError):  # Training would also stop: the loader compares each image it reads.
        [data[i] for i in range(len(data))]
    image.write_bytes(good)
    assert md.prepare(package, local, ["triplets"], full=True) == {
        "package_files": 11, "tables": 5, "recordings": 4, "images": 16, "not_checked": 0}
    with (package / "cholec80/video01.tar").open("ab") as handle:
        handle.write(b"x")
    md.prepare(package, local, ["triplets"])  # Another task's archive is outside a task check.
    with pytest.raises(ValueError, match="not the released file"):
        md.check_package(package)


def test_advice_leads_out_of_a_damaged_copy(release):
    _, package, local = release
    md.prepare(package, local)
    folder = local / md.VERSION / "images/cholec80/video02"
    (folder / "_cache_meta.json").unlink()
    with pytest.raises(ValueError, match="Delete .*video02 and prepare the data again"):
        md.prepare(package, local)
    shutil.rmtree(folder)
    assert md.prepare(package, local)["recordings"] == 4


def test_a_stopped_copy_is_named_and_a_changed_readme_refused(release, capsys):
    _, package, local = release
    (local / ".unpacking-old").mkdir(parents=True)
    md.prepare(package, local)
    assert ".unpacking-old" in capsys.readouterr().out
    (package / "README.md").write_text("other rules")
    with pytest.raises(ValueError, match="README"):
        md.prepare(package, local)


def test_an_install_without_the_repository_says_what_to_do(monkeypatch, tmp_path):
    monkeypatch.setattr(md, "TRUSTED_LIST", tmp_path / "none.json")
    with pytest.raises(FileNotFoundError, match="pip install -e"):
        md.trusted_list()


def test_a_windows_checkout_keeps_the_digests():
    rules = (md.TRUSTED_LIST.parents[2] / ".gitattributes").read_text()
    assert "eol=lf" in rules and "manifests/** -text" in rules
