"""Synthetic tests for the aggregate digest check."""
import hashlib
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from verify_digests import main, verify  # noqa: E402


def setup_case(tmp_path: Path, **overrides: str) -> list[str]:
    root = tmp_path / "root"
    root.mkdir()
    (root / "secret_name.csv").write_bytes(b"synthetic")
    expected = {"secret_name.csv": hashlib.sha256(b"synthetic").hexdigest(), **overrides}
    listing = tmp_path / "expected.json"
    listing.write_text(json.dumps(expected), encoding="utf-8")
    return ["--root", str(root), "--expected", str(listing)]


def test_match_prints_totals_only(tmp_path, capsys):
    assert main(setup_case(tmp_path)) == 0
    out = capsys.readouterr().out
    assert json.loads(out) == {"checked": 1, "match": 1, "mismatch": 0, "missing": 0}
    assert "secret_name" not in out


def test_changed_and_missing_files_fail(tmp_path, capsys):
    args = setup_case(tmp_path, **{"absent.csv": "0" * 64})
    (tmp_path / "root" / "secret_name.csv").write_bytes(b"changed")
    report = tmp_path / "report.json"
    assert main(args + ["--report", str(report)]) == 1
    assert json.loads(capsys.readouterr().out) == {"checked": 2, "match": 0, "mismatch": 1, "missing": 1}
    assert json.loads(report.read_text()) == {"secret_name.csv": "mismatch", "absent.csv": "missing"}
    with pytest.raises(FileExistsError):
        main(args + ["--report", str(report)])


def test_rejects_escape_bad_digest_empty_and_repeated(tmp_path):
    with pytest.raises(ValueError):
        verify(tmp_path, {"../outside": "0" * 64})
    listing = tmp_path / "bad.json"
    for text in ("{}", '{"a": "xyz"}', '{"a": "%s", "a": "%s"}' % ("0" * 64, "1" * 64)):
        listing.write_text(text, encoding="utf-8")
        with pytest.raises(ValueError):
            main(["--root", str(tmp_path), "--expected", str(listing)])
