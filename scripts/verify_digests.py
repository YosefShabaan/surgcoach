"""Compare files with pinned SHA-256 digests and print aggregate results only.

The digest list is JSON: {"relative/path": "<64 hex characters>", ...}. Keep the
list and any detailed report in private storage. Standard output never names a file.
A pass is internal automated verification. It is not an independent review.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _unique(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("The digest list repeats a path.")
    return result


def load_expected(path: Path) -> dict[str, str]:
    data = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique)
    if not isinstance(data, dict) or not data:
        raise ValueError("The digest list must be a non-empty JSON object.")
    for value in data.values():
        if not isinstance(value, str) or not re.fullmatch(r"[0-9a-fA-F]{64}", value):
            raise ValueError("Every digest must be 64 hexadecimal characters.")
    return {name: value.lower() for name, value in data.items()}


def verify(root: Path, expected: dict[str, str]) -> dict[str, str]:
    """Return match, mismatch or missing for each path. Reject paths outside root."""
    base = root.resolve()
    results: dict[str, str] = {}
    for name, digest in expected.items():
        target = (base / name).resolve()
        if not target.is_relative_to(base):
            raise ValueError("A listed path is outside the root.")
        if not target.is_file():
            results[name] = "missing"
        else:
            results[name] = "match" if sha256_file(target) == digest else "mismatch"
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--expected", type=Path, required=True)
    parser.add_argument("--report", type=Path, help="new private JSON file with per-file results")
    args = parser.parse_args(argv)
    results = verify(args.root, load_expected(args.expected))
    if args.report:
        with args.report.open("x", encoding="utf-8") as stream:
            json.dump(results, stream, indent=2, sort_keys=True)
    states = list(results.values())
    print(json.dumps({"checked": len(states),
                      **{state: states.count(state) for state in ("match", "mismatch", "missing")}}))
    return 0 if all(state == "match" for state in states) else 1


if __name__ == "__main__":
    raise SystemExit(main())
