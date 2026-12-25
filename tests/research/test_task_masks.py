"""Synthetic batches only. No frame, label or model weight is read."""
import numpy as np
import pytest

from surgcoach.research.task_masks import (MASK_KEYS, TASKS, action_histories, action_history, apply_exclusions,
                                       gap_reasons, supervised_rows)

torch = pytest.importorskip("torch")
from surgcoach.data import multitask_v2 as v2  # noqa: E402
from surgcoach.research.masked_loss import TASK_SPECS, masked_multitask_loss  # noqa: E402

N = 6


def make(active=True, seed=0):
    gen = torch.Generator().manual_seed(seed)
    logits = {t: torch.randn(N, spec[3], generator=gen, requires_grad=True) for t, spec in TASK_SPECS.items()}
    batch = {}
    for target, mask, kind, width in TASK_SPECS.values():
        batch[mask] = torch.full((N,), active)
        batch[target] = (torch.randint(0, width, (N,), generator=gen) if kind == "class"
                         else torch.randint(0, 2, (N, width), generator=gen).float())
    return logits, batch


def test_class_dictionaries_match_the_v2_contract():
    sizes = {t: spec[3] for t, spec in TASK_SPECS.items()}
    assert sizes == {"phase": v2.NUM_PHASES, "tools": v2.NUM_TOOLS, "cvs": v2.NUM_CVS_CLASSES,
                     "triplets": v2.NUM_TRIPLETS, "action": v2.NUM_ACTIONS}
    assert tuple(TASK_SPECS) == TASKS and tuple(s[1] for s in TASK_SPECS.values()) == MASK_KEYS


@pytest.mark.parametrize("task", TASKS)
def test_absent_task_adds_nothing_and_leaves_the_others(task):
    logits, batch = make()
    full = masked_multitask_loss(logits, batch)
    batch[TASK_SPECS[task][1]][:] = False
    part = masked_multitask_loss(logits, batch)
    assert part.counts[task] == 0 and task not in part.per_task
    for other in set(TASKS) - {task}:
        assert torch.equal(part.per_task[other], full.per_task[other])
    assert torch.allclose(part.total, full.total - full.per_task[task])
    part.total.backward()
    assert logits[task].grad is None


def test_fully_inactive_batch_has_no_total():
    logits, batch = make(active=False)
    result = masked_multitask_loss(logits, batch)
    assert result.total is None and result.per_task == {} and set(result.counts.values()) == {0}


@pytest.mark.parametrize("task", TASKS)
def test_denominator_is_the_active_count(task):
    target, mask, _, _ = TASK_SPECS[task]
    logits, batch = make()
    batch[mask] = torch.tensor([True, False, True, False, False, True])
    keep = batch[mask]
    small = {k: v[keep] for k, v in batch.items()}
    direct = masked_multitask_loss({task: logits[task][keep]}, small)
    result = masked_multitask_loss({task: logits[task]}, batch)
    assert result.counts[task] == 3 and torch.allclose(result.total, direct.total)


@pytest.mark.parametrize("task", TASKS)
def test_masked_rows_cannot_matter(task):
    target, mask, kind, _ = TASK_SPECS[task]
    logits, batch = make()
    batch[mask][2] = False
    before = masked_multitask_loss({task: logits[task]}, batch).total
    changed = logits[task].detach().clone()
    changed[2] = float("nan")
    changed.requires_grad_()
    batch[target][2] = -1
    after = masked_multitask_loss({task: changed}, batch).total
    assert torch.equal(before, after)
    after.backward()
    assert torch.isfinite(changed.grad).all() and not changed.grad[2].any()


def test_active_sentinel_is_an_error_not_a_label():
    logits, batch = make()
    for target in ("phase_id", "two_structures", "action_id"):
        bad = {**batch, target: batch[target].clone()}
        bad[target][0] = -1
        with pytest.raises(ValueError):
            masked_multitask_loss(logits, bad)
    bad = {**batch, "tool_vec": batch["tool_vec"].clone()}
    bad["tool_vec"][0, 0] = -1
    with pytest.raises(ValueError):
        masked_multitask_loss(logits, bad)


def test_bad_settings_are_errors():
    logits, batch = make()
    for weights in ({"phase": 1.0}, dict.fromkeys(TASKS, 0.0), dict.fromkeys(TASKS, float("nan"))):
        with pytest.raises(ValueError):
            masked_multitask_loss(logits, batch, weights)
    with pytest.raises(ValueError):
        masked_multitask_loss(logits, {**batch, "has_cvs": batch["has_cvs"].long()})
    with pytest.raises(ValueError):
        masked_multitask_loss({}, batch)


def test_holds_and_black_frames_turn_off_all_five_masks():
    masks = {key: [True] * 4 for key in MASK_KEYS}
    masks["has_triplets"] = [True, False, True, True]
    out = apply_exclusions(masks, held=[False, False, True, False], unusable_image=[False, False, False, True])
    assert out["has_triplets"].tolist() == [True, False, False, False]
    for key in set(MASK_KEYS) - {"has_triplets"}:
        assert out[key].tolist() == [True, True, False, False]
    assert masks["has_phase"] == [True] * 4
    with pytest.raises(ValueError):
        apply_exclusions({k: masks[k] for k in MASK_KEYS[:4]}, held=[False] * 4, unusable_image=[False] * 4)
    with pytest.raises(ValueError):
        apply_exclusions({k: [1] * 4 for k in MASK_KEYS}, held=[False] * 4, unusable_image=[False] * 4)


def test_known_triplet_on_a_black_frame_gives_no_loss():
    logits, batch = make()
    masks = apply_exclusions({k: batch[k].numpy() for k in MASK_KEYS}, held=[False] * N,
                             unusable_image=[True] * N)
    batch.update({k: torch.from_numpy(v) for k, v in masks.items()})
    assert batch["triplet_vec"].any()
    assert masked_multitask_loss(logits, batch).total is None


@pytest.mark.parametrize("steps", [3, 16])
def test_action_history_around_a_gap(steps):
    listed = [s for s in range(60) if not 30 <= s < 33]
    assert action_history(listed, 0, steps).tolist() == [False] * (steps - 1) + [True]
    assert action_history(listed, steps - 1, steps).all()
    after = action_history(listed, 33, steps)
    assert after[-1] and not after[-4:-1].any()
    assert action_history(listed, 33 + steps - 1, steps).all()
    assert not action_history(listed, 31, steps)[-1]


def test_history_is_causal_and_independent_of_the_target():
    listed = list(range(10))
    before = action_history(listed, 9, 3)
    assert np.array_equal(before, action_history(listed + [10, 11, 50], 9, 3))
    # A listed target keeps its own mask even when its history is incomplete.
    history = action_history([5], 5, 3)
    assert history[-1] and not history.all()
    for bad in (([1.0], 1, 3), ([-1], 1, 3), ([1], 1, 0), ([1], True, 3)):
        with pytest.raises(ValueError):
            action_history(*bad)


def test_published_history_arithmetic():
    """Three-step histories: complete, incomplete at the start, and broken after a gap."""
    operations = {"a": list(range(20)), "b": [s for s in range(20) if s not in (8, 9)]}
    complete = start = gap = 0
    for listed in operations.values():
        for second in listed:
            history = action_history(listed, second, 3)
            complete += bool(history.all())
            if not history.all():
                start += second < listed[0] + 2
                gap += second >= listed[0] + 2
    assert (complete, start, gap) == (32, 4, 2)
    assert 72_512 + 160 + 14 == 72_686


def test_weights_scale_their_own_task():
    logits, batch = make()
    base = masked_multitask_loss(logits, batch)
    weights = {task: float(i + 1) for i, task in enumerate(TASKS)}
    weighted = masked_multitask_loss(logits, batch, weights)
    expected = sum(weights[t] * base.per_task[t] for t in TASKS)
    assert torch.allclose(weighted.total, expected) and not torch.allclose(weighted.total, base.total)


def test_active_non_finite_output_is_an_error():
    logits, batch = make()
    broken = logits["phase"].detach().clone()
    broken[1, 0] = float("nan")
    with pytest.raises(ValueError, match="Non-finite"):
        masked_multitask_loss({"phase": broken}, batch)


def test_the_v2_validator_accepts_held_rows_only_without_targets():
    pd = pytest.importorskip("pandas")
    videos = ["video01", "video01", "video15", "video15"]
    held = [v == "video15" for v in videos]
    frame = pd.DataFrame({
        "video_id": videos, "timestamp_sec": [0, 1, 0, 1], "frame_idx": [0, 25, 0, 25], "split": "train",
        "domain": "cholec80", "img_relpath": [f"{v}/{s:06d}.jpg" for v, s in zip(videos, [0, 1, 0, 1])], "phase_id": 0, "tool_vec": "0;0;0;0;0;0;0",
        "two_structures": -1, "triplet_ids": "-1", "action_id": -1, "has_phase": 1, "has_tools": 1, "has_cvs": 0,
        "has_triplets": 0, "has_action": 0, "identity_verified": 1, "joint_training_eligible": 0,
        "surgery_hold": [int(h) for h in held], "is_black_frame": 0, "cvs_observed_grade": -1, "has_cvs_observation": 0,
        "cvs_grade_origin": "no_cvs_row", "recorded_triplet_ids": "-1", "is_action_gap": 0, "action_hist3_complete": 0,
        "action_hist3_reason": "no_action", "action_hist16_complete": 0})
    with pytest.raises(ValueError, match="Held surgery rows"):
        v2.validate_v2_manifest_df(frame)
    before = {key: frame[key].astype(bool).to_numpy() for key in MASK_KEYS}
    masks = apply_exclusions(before, held=held, unusable_image=[False] * 4)
    for key in MASK_KEYS:
        frame[key] = masks[key].astype(int)
    v2.validate_v2_manifest_df(frame)
    keep = supervised_rows(masks)
    assert set(frame[~keep]["video_id"]) == {"video15"} and "video15" not in set(frame[keep]["video_id"])


def test_supervised_rows_needs_all_five_masks():
    masks = {key: np.array([False, key == "has_cvs"]) for key in MASK_KEYS}
    assert supervised_rows(masks).tolist() == [False, True]
    for bad in ({**masks, "has_cvs": np.array([0, 1])}, {"has_cvs": masks["has_cvs"]},
                {**masks, "has_cvs": np.array([True])}):
        with pytest.raises(ValueError):
            supervised_rows(bad)


def test_a_gap_keeps_its_source_reason_and_gets_no_target():
    listed = [0, 1, 6, 7, 9]
    segments = [("Dissecting", 0, 2), ("Clutching", 2, 4), ("Clutching", 4, 5), ("Cutting", 4, 5), ("Idle", 6, 8),
                ("Cutting", 8, 9)]
    reasons = gap_reasons(listed, segments, ["Clutching"])
    # Second 4 has two classes and second 8 a listed class, so both need a person.
    assert reasons == {2: "excluded_class:Clutching", 3: "excluded_class:Clutching", 4: "conflict",
                       5: "unexplained", 8: "conflict"}
    assert not action_history(listed, 6, 3)[:2].any()
    assert gap_reasons([], segments, ["Clutching"]) == {} and gap_reasons([5], [], []) == {}


@pytest.mark.parametrize("listed, segments", [
    ([-1, 2], []), ([True, 2], []), ([0, 2.0], []), ([0, 2], [("Cutting", 2, 2)]), ([0, 2], [("Cutting", 1.0, 2)])])
def test_gap_reasons_refuses_invalid_times(listed, segments):
    with pytest.raises(ValueError):
        gap_reasons(listed, segments, [])


def test_many_histories_equal_single_ones():
    listed, seconds = [0, 1, 2, 5, 6, 9], [0, 2, 5, 6, 9]
    many = action_histories(listed, seconds, 4)
    assert many.shape == (5, 4)
    assert all((row == action_history(listed, s, 4)).all() for row, s in zip(many, seconds))
    assert action_histories(listed, [], 4).shape == (0, 4)
