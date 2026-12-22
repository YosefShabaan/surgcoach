"""Masked multi-task loss with explicit denominators (M04). No training loop is included."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass

import torch
from torch.nn import functional as F

# task: (target key, mask key, kind, number of outputs)
TASK_SPECS = {
    "phase": ("phase_id", "has_phase", "class", 7),
    "tools": ("tool_vec", "has_tools", "multilabel", 7),
    "cvs": ("two_structures", "has_cvs", "class", 3),
    "triplets": ("triplet_vec", "has_triplets", "multilabel", 100),
    "action": ("action_id", "has_action", "class", 7),
}


@dataclass(frozen=True)
class MaskedLoss:
    """``total`` is None when nothing in the batch is supervised. Skip the optimizer step then."""

    total: torch.Tensor | None
    per_task: dict[str, torch.Tensor]
    counts: dict[str, int]


def masked_multitask_loss(
    logits: Mapping[str, torch.Tensor],
    batch: Mapping[str, torch.Tensor],
    weights: Mapping[str, float] | None = None,
) -> MaskedLoss:
    """Average each task over its own active rows, then add the weighted tasks.

    Inactive rows are removed before the loss is computed. Their targets and logits
    therefore cannot matter, even when they hold sentinels or NaN. A task with no
    active row is left out instead of being counted as zero.
    """
    if not logits or not set(logits) <= set(TASK_SPECS):
        raise ValueError("Unknown or empty task outputs")
    weights = {task: 1.0 for task in logits} if weights is None else dict(weights)
    if set(weights) != set(logits) or any(not (0 < w < float("inf")) for w in weights.values()):
        raise ValueError("Give one finite positive weight per task")

    per_task, counts, terms = {}, {}, []
    for task, output in logits.items():
        target_key, mask_key, kind, width = TASK_SPECS[task]
        target, mask = batch[target_key], batch[mask_key]
        if mask.dtype != torch.bool or mask.ndim != 1 or output.shape != (len(mask), width) or len(target) != len(mask):
            raise ValueError(f"Shape or mask type mismatch for {task}")
        counts[task] = int(mask.sum())
        if not counts[task]:
            continue
        chosen, truth = output[mask], target[mask]
        if kind == "class":
            if truth.dtype != torch.long or truth.ndim != 1 or truth.min() < 0 or truth.max() >= width:
                raise ValueError(f"Active {task} target outside the class dictionary")
            loss = F.cross_entropy(chosen, truth)
        else:
            if truth.shape != chosen.shape or not bool(((truth == 0) | (truth == 1)).all()):
                raise ValueError(f"Active {task} target is not binary")
            loss = F.binary_cross_entropy_with_logits(chosen, truth.to(chosen.dtype))
        if not torch.isfinite(loss):
            raise ValueError(f"Non-finite loss for {task}")
        per_task[task] = loss
        terms.append(weights[task] * loss)
    return MaskedLoss(torch.stack(terms).sum() if terms else None, per_task, counts)
