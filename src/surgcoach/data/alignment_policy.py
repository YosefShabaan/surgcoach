"""Cross-source alignment governance and causal subsecond availability checks (V2.1-rc1).

Pure Python stdlib. Encodes zero-leakage calibration eligibility rules without storing
any sealed-test or validation per-case timing offsets.
"""
from __future__ import annotations

from collections.abc import Mapping, Sequence, Set as AbstractSet
from typing import Any

# Historical RGB-probed cases from prior offset exploration (IDs only — NO offsets embedded).
# These cases are excluded from fresh unbiased calibration selection.
HISTORICAL_RGB_PROBED_CASES: frozenset[str] = frozenset(
    {
        "video01",
        "video02",
        "video05",
        "video13",
        "video18",
        "video22",
        "video23",
        "video25",
        "video27",
        "video31",
        "video36",
        "video40",
    }
)


def evaluate_calibration_eligibility(
    *,
    video_id: str,
    v1_split: str,
    c80_reference_split: str,
    source_reference_split: str,
    is_held_surgery: bool = False,
    identity_verified: bool = True,
    is_black_frame: bool = False,
    is_vid56: bool = False,
    is_internal_gap: bool = False,
    has_tie_or_contradiction: bool = False,
    prior_probed_cases: AbstractSet[str] = HISTORICAL_RGB_PROBED_CASES,
) -> tuple[bool, list[str]]:
    """Determine whether a case/sample is eligible for cross-source alignment calibration.

    Requires strict triple-train agreement (`v1_split == c80_reference_split ==
    source_reference_split == "train"`), verified identity, unheld surgery, non-black RGB,
    non-VID56, non-gap, contradiction-free, and never previously probed.
    """
    reasons: list[str] = []
    if v1_split != "train":
        reasons.append(f"v1_split_not_train:{v1_split}")
    if c80_reference_split != "train":
        reasons.append(f"c80_reference_not_train:{c80_reference_split}")
    if source_reference_split != "train":
        reasons.append(f"source_reference_not_train:{source_reference_split}")
    if is_held_surgery:
        reasons.append("held_surgery")
    if not identity_verified:
        reasons.append("unverified_identity")
    if is_black_frame:
        reasons.append("black_frame")
    if is_vid56:
        reasons.append("vid56_quarantined")
    if is_internal_gap:
        reasons.append("internal_gap")
    if has_tie_or_contradiction:
        reasons.append("tie_or_contradiction")
    if video_id in prior_probed_cases:
        reasons.append("prior_rgb_probed_case")
    return (len(reasons) == 0, reasons)


def check_causal_subsecond_availability(
    source_key_sec: int,
    offset_frames: int,
    replay_cutoff_frame: int,
    *,
    fps: int = 25,
) -> tuple[bool, int]:
    """Check whether a frame aligned by `offset_frames` has arrived by `replay_cutoff_frame`.

    Example: at 25 FPS, a `+2` frame offset (`+80 ms`) for `source_key_sec=10` maps to
    target frame `252`, so it MUST remain masked at `replay_cutoff_frame=250` (`10.00 s`)
    and `251`, and becomes available only when `replay_cutoff_frame >= 252`.
    """
    if fps <= 0:
        raise ValueError(f"fps must be positive, got {fps}")
    target_frame = int(source_key_sec) * int(fps) + int(offset_frames)
    available = target_frame >= 0 and target_frame <= int(replay_cutoff_frame)
    return available, target_frame


def evaluate_offset_decision(
    candidate_scores: Mapping[int, float] | Sequence[tuple[int, float]],
    *,
    has_contradiction: bool = False,
    min_margin: float = 1e-9,
) -> dict[str, Any]:
    """Accept an offset only when uniquely supported; never apply a global shift fallback."""
    if has_contradiction:
        return {"accepted": False, "offset_frames": None, "reason": "contradictory_evidence"}
    items = list(candidate_scores.items()) if isinstance(candidate_scores, Mapping) else list(candidate_scores)
    if not items:
        return {"accepted": False, "offset_frames": None, "reason": "no_candidates"}

    ranked = sorted(((int(off), float(sc)) for off, sc in items), key=lambda x: (-x[1], x[0]))
    best_off, best_score = ranked[0]
    if len(ranked) > 1 and (best_score - ranked[1][1]) <= min_margin:
        return {
            "accepted": False,
            "offset_frames": None,
            "reason": f"tie_between_{best_off}_and_{ranked[1][0]}",
        }
    return {
        "accepted": True,
        "offset_frames": best_off,
        "best_score": best_score,
        "reason": "unique_winner_pending_human_review",
    }
