"""Plan a one-recording 1 FPS cache smoke test (K01). Dry run only.

Reads the frozen split and private facts about ONE recording, checks the
preconditions and writes a run card. It opens no video and extracts nothing.
Keep the facts file and the card in private storage. Standard output shows only the
status and reason codes, because exact sizes can identify a recording.

Facts file (JSON): {"parent", "source_sha256", "source_bytes", "frames", "fps",
"width", "height", "permission_reference"}. Take the values from the verified decode
ledger. ``permission_reference`` points to the private record that allows this read.
"""
from __future__ import annotations

import argparse
import json
import math
import os
from pathlib import Path
import re
import shutil

FACTS = {"parent": str, "source_sha256": str, "source_bytes": int, "frames": int, "fps": int,
         "width": int, "height": int, "permission_reference": str}
# Both shapes occur in the source. A later run must cover the other one.
SHAPES = {(854, 480), (1920, 1080)}
FROZEN_SPLIT = Path(__file__).resolve().parents[1] / "manifests" / "v1.0" / "splits_v1.json"


def expected_samples(frames: int, fps: int) -> int:
    """Frames 0, fps, 2*fps, ... that exist. This is the count the extractor writes."""
    return math.ceil(frames / fps)


def build_card(facts: dict, split: dict, held: set[str], destination: Path, *,
               kib_per_image: tuple[float, float], free_bytes: int) -> dict:
    problems = []
    if set(facts) != set(FACTS) or any(type(facts[k]) is not t for k, t in FACTS.items() if k in facts):
        raise ValueError("The facts file must have exactly the documented fields and types")
    if facts["frames"] <= 0 or facts["fps"] <= 0 or facts["source_bytes"] <= 0:
        raise ValueError("Sizes must be positive")
    low, high = kib_per_image
    if not 0 < low <= high < math.inf:
        raise ValueError("Invalid image size range")
    if set(split) != {"train", "val", "test"} or not all(isinstance(v, list) for v in split.values()):
        raise ValueError("Expected the frozen train, val and test lists")
    parents = [p for group in split.values() for p in group]
    if len(set(parents)) != len(parents):
        raise ValueError("A recording is repeated in the frozen split")
    if not held <= set(parents):
        # A misspelled hold must not silently release a recording.
        raise ValueError("A held recording is missing from the frozen split")
    if facts["parent"] not in split["train"]:
        problems.append("not_in_frozen_training")
    if not held:
        # Two recordings are on hold. An empty list means the wrong file.
        problems.append("no_holds_listed")
    if facts["parent"] in held:
        problems.append("recording_on_hold")
    if not re.fullmatch(r"[0-9a-f]{64}", facts["source_sha256"]):
        problems.append("missing_source_digest")
    if not facts["permission_reference"].strip():
        problems.append("missing_permission")
    if facts["fps"] != 25:
        problems.append("unexpected_frame_rate")
    if (facts["width"], facts["height"]) not in SHAPES:
        problems.append("unexpected_dimensions")
    if os.path.lexists(destination):
        problems.append("destination_exists")

    samples = expected_samples(facts["frames"], facts["fps"])
    # A tar member takes a 512-byte header and pads its data to 512 bytes.
    tar_low = samples * (512 + low * 1024)
    tar_high = samples * (1024 + high * 1024) + 10240
    # Extracted images, the temporary tar and the final tar can exist together.
    need = math.ceil(3 * tar_high)
    if free_bytes < need:
        problems.append("not_enough_space")
    return {
        "status": "BLOCKED" if problems else "READY_FOR_APPROVAL",
        "problems": problems,
        "recording": facts,
        "expected_images": samples,
        "last_frame_index": (samples - 1) * facts["fps"],
        "read_bytes": facts["source_bytes"],
        "archive_bytes_estimate": [math.floor(tar_low), math.ceil(tar_high)],
        "working_space_needed": need,
        "destination": str(destination),
        "stop_if": ["source digest differs", "image count differs", "a decoded shape differs",
                    "an existing file would be overwritten"],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--facts", type=Path, required=True)
    parser.add_argument("--split", type=Path, required=True)
    parser.add_argument("--held", type=Path, required=True, help="JSON list of held recordings")
    parser.add_argument("--destination", type=Path, required=True, help="new folder that must not exist")
    parser.add_argument("--card", type=Path, required=True, help="new private JSON file")
    parser.add_argument("--kib-per-image", type=float, nargs=2, default=(10.0, 60.0), metavar=("LOW", "HIGH"))
    args = parser.parse_args(argv)
    if args.split.read_bytes() != FROZEN_SPLIT.read_bytes():
        raise ValueError("The split file is not the frozen V1 split of this checkout")
    facts, split, held = (json.loads(p.read_text(encoding="utf-8")) for p in (args.facts, args.split, args.held))
    if not isinstance(held, list) or not all(isinstance(h, str) for h in held):
        raise ValueError("The held file must be a JSON list of names")
    if args.destination.absolute() in (args.card.absolute(), *args.card.absolute().parents):
        raise ValueError("Write the card outside the destination")
    root = args.destination.absolute()
    while not root.exists():
        root = root.parent
    if not root.is_dir():
        raise ValueError("The destination is under a file")
    card = build_card(facts, split, set(held), args.destination, kib_per_image=tuple(args.kib_per_image),
                      free_bytes=shutil.disk_usage(root).free)
    with args.card.open("x", encoding="utf-8") as stream:
        json.dump(card, stream, indent=2)
    print(json.dumps({k: card[k] for k in ("status", "problems")}))
    return 0 if card["status"] == "READY_FOR_APPROVAL" else 1


if __name__ == "__main__":
    raise SystemExit(main())
