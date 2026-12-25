"""The frozen recording split, read from the repository and checked by digest."""
from __future__ import annotations

from collections.abc import Mapping, Sequence
import json
from pathlib import Path

from surgcoach.data.io_safety import sha256_file

SPLIT_SHA256 = "a28ef4212881240a9c1bad0a66b92ebb83e1498adfa9b6517405440287ea2764"
SPLIT_FILE = Path(__file__).resolve().parents[3] / "manifests" / "v1.0" / "splits_v1.json"


def split_map(splits: Mapping[str, Sequence[str]]) -> dict[str, str]:
    result = {str(v): str(s) for s, videos in splits.items() for v in videos}
    if len(result) != sum(len(v) for v in splits.values()):
        raise ValueError("A recording is in two splits")
    return result


def frozen_split_of(path: Path = SPLIT_FILE, sha256: str = SPLIT_SHA256) -> dict[str, str]:
    """Return recording to split. Any file but the frozen one is refused."""
    if not Path(path).is_file():
        raise FileNotFoundError(f"{path} is missing. Install from a clone of the repository with: pip install -e .")
    if sha256_file(path) != sha256:
        raise ValueError("The split file is not the frozen split")
    return split_map(json.loads(path.read_text(encoding="utf-8")))
