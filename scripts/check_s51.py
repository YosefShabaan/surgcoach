"""Independent repeat of S51: hash the nine files and compare them with the list kept in Git.

    python scripts/check_s51.py splits_v1=<path> v1_0_manifest=<path> ... v2_1_summary_json=<path>

PASS needs all nine. The output shows names and states only, never a path, so it can be shared.
A PASS on the machine of the person who built the files is not an independent repeat.
"""
from __future__ import annotations

import json
from pathlib import Path
import sys

from surgcoach.data.io_safety import sha256_file

TRUSTED = Path(__file__).resolve().parents[1] / "configs" / "s51_trusted_digests.json"


def check(paths: dict[str, Path], trusted: dict[str, str] | None = None) -> dict[str, object]:
    if trusted is None:
        listed = json.loads(TRUSTED.read_text(encoding="utf-8"))
        trusted = {**listed["pinned_inputs"], **listed["release_outputs"]}
    if unknown := sorted(set(paths) - set(trusted)):
        raise ValueError(f"Unknown names: {unknown}. Use {sorted(trusted)}")
    state = {}
    for name, digest in trusted.items():
        path = paths.get(name)
        state[name] = "NOT GIVEN" if path is None else "MISSING" if not path.is_file() else (
            "MATCH" if sha256_file(path) == digest else "DIFFERENT")
    seen = set(state.values())
    status = "FAIL" if seen & {"MISSING", "DIFFERENT"} else "PARTIAL" if "NOT GIVEN" in seen else "PASS"
    return {"status": status, "matches": sum(s == "MATCH" for s in state.values()), "of": len(state), "files": state}


def main() -> int:
    pairs = [a.split("=", 1) for a in sys.argv[1:]]
    if not pairs or any(len(p) != 2 for p in pairs) or len({p[0] for p in pairs}) != len(pairs):
        print(__doc__)
        return 2
    result = check({name: Path(path) for name, path in pairs})
    print(json.dumps(result, indent=1))
    return 0 if result["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
