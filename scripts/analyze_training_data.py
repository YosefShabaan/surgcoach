"""Describe balance, redundancy, label structure and image quality of every task. Nothing is changed.

Training data is described in full. Validation is described with counts only. Quality thresholds come
from the training images (see QUALITY_RULES). Test data is not read. The report is aggregate, and recording
names appear only for training recordings, so keep the file private.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
import gzip
import json
from pathlib import Path
import re
import zipfile

import numpy as np
import pandas as pd

from surgcoach.data.io_safety import ensure_safe_output_dir
from surgcoach.data.task_views import TASKS, read_view

# Technical flags use fixed limits. The others are the outer part of the training distribution. For the red share,
# sharpness and contrast, 15 training images in each of eight bands were viewed, and the limit is where most still look poor.
# A flag describes an image. It never removes one: hard scenes are part of surgery.
QUALITY_RULES = {
    "black": ("technical", lambda d, q: d["max"] <= 16),
    "flat": ("technical", lambda d, q: d["std"] < 2),
    # Against the recording's own middle value: a narrow scope leaves a wide black edge around a good image.
    "dark": ("training percentile 1 of brightness against the recording's median", lambda d, q: d["own_level"] < q["own_level"][0.01]),
    "overexposed": ("training percentile 99 of the saturated share", lambda d, q: d["bright_share"] > q["bright_share"][0.99]),
    "low_contrast": ("training percentile 0.25 of contrast", lambda d, q: d["contrast"] < q["contrast"][0.0025]),
    "blurred": ("training percentile 1 of sharpness", lambda d, q: d["sharpness"] < q["sharpness"][0.01]),
    "haze": ("dark channel above percentile 97 and saturation below percentile 25",
             lambda d, q: (d["dark_channel"] > q["dark_channel"][0.97]) & (d["saturation"] < q["saturation"][0.25])),
    "not_tissue": ("red share below training percentile 1.5", lambda d, q: d["red_share"] < q["red_share"][0.015]),
    "fast_change": ("training percentile 98 of the change from the second before", lambda d, q: d["change"] > q["change"][0.98]),
    "still": ("change from the second before is under 1 grey level", lambda d, q: (d["change"] >= 0) & (d["change"] < 1)),
}
# What a look at training images for each flag showed. Only the first group means that there is little to see.
FLAG_MEANING = {
    "no_view": ("black", "flat", "not_tissue"), "poor_view": ("dark", "blurred", "low_contrast"),
    "description_only": ("overexposed", "haze", "fast_change", "still"),  # Mostly good images: a bright tool, a pale scene.
}
LEVELS = (0.0025, 0.01, 0.015, 0.02, 0.05, 0.25, 0.5, 0.75, 0.95, 0.97, 0.98, 0.99)


def quality_table(path: Path) -> tuple[pd.DataFrame, dict[str, dict[float, float]]]:
    data = pd.read_csv(path)
    data["own_level"] = data["mean"] / data.groupby("video_id")["mean"].transform("median")
    train = data[(data["split"] == "train") & (data["max"] > 16)]  # Held recordings have their own split name.
    if train["video_id"].str[-2:].isin(["15", "37"]).any():
        raise ValueError("A held recording is among the training images")
    limits = {c: {p: float(train.loc[train[c] >= 0, c].quantile(p)) for p in LEVELS}
              for c in ("mean", "own_level", "std", "dark_share", "bright_share", "sharpness", "contrast", "saturation", "dark_channel", "red_share", "change")}
    for name, (_, rule) in QUALITY_RULES.items():
        data[name] = rule(data, limits)
    return data, limits


def classes_of(task: str, target: str) -> list[str]:
    if task == "tools":
        return [str(i) for i, b in enumerate(target.split(";")) if b == "1"] or ["none"]
    return target.split(";")


def runs(rows: pd.DataFrame) -> pd.Series:
    """Number the runs of the same target in neighbouring seconds of one recording."""
    new = (rows["video_id"] != rows["video_id"].shift()) | (rows["timestamp_sec"] != rows["timestamp_sec"].shift() + 1) | (
        rows["target"] != rows["target"].shift())
    return new.cumsum()


def effective(counts) -> float:
    """Number of equal parts that would give the same concentration."""
    share = np.asarray(list(counts), dtype=float)
    return float(share.sum() ** 2 / (share ** 2).sum()) if share.sum() else 0.0


def left_out_accuracy(rows: pd.DataFrame, feature: str) -> float:
    """Accuracy of guessing the commonest target for a feature value, learned from the other recordings."""
    table = rows.groupby([feature, "video_id", "target"], observed=True).size()
    whole = table.groupby(level=[0, 2]).sum()
    right = 0
    for video, part in rows.groupby("video_id"):
        own = table.xs(video, level=1)
        rest = whole.sub(own, fill_value=0)
        guess = rest[rest > 0].groupby(level=0).idxmax().map(lambda x: x[1])
        right += int((part[feature].map(guess) == part["target"]).sum())
    return right / len(rows)


def composition(rows: pd.DataFrame, weights: np.ndarray, task: str, draws: int) -> dict[str, float]:
    """Expected make-up of ``draws`` weighted samples with replacement."""
    p = weights / weights.sum()
    share: Counter = Counter()
    for names, value in zip(rows["classes"], p):
        for name in names:
            share[name] += value
    videos = pd.Series(p).groupby(rows["video_id"].to_numpy()).sum()
    return {"rarest_class_share": min(share.values()), "commonest_class_share": max(share.values()),
            "largest_recording_share": float(videos.max()), "effective_recordings": effective(videos),
            "different_samples_expected": float((1 - (1 - p) ** draws).sum() / len(p))}


def describe(task: str, view: Path, quality: pd.DataFrame | None) -> dict[str, object]:
    result: dict[str, object] = {}
    for split in ("train", "val"):
        rows = pd.DataFrame(read_view(view, split))[["video_id", "timestamp_sec", "target"]]
        rows["timestamp_sec"] = rows["timestamp_sec"].astype(int)
        rows = rows.sort_values(["video_id", "timestamp_sec"]).reset_index(drop=True)
        rows["run"], rows["classes"] = runs(rows), [classes_of(task, t) for t in rows["target"]]
        long = rows.explode("classes")
        support = {}
        for name, part in long.groupby("classes"):
            videos = part["video_id"].value_counts()
            support[name] = {"samples": len(part), "recordings": len(videos), "runs": int(part["run"].nunique()),
                             "effective_recordings": round(effective(videos), 1), "largest_recording_share": round(float(videos.iloc[0] / len(part)), 3)}
        per_video = rows["video_id"].value_counts()
        entry = {"samples": len(rows), "recordings": len(per_video), "runs_of_one_label": int(rows["run"].nunique()),
                 "median_run_seconds": float(rows.groupby("run").size().median()), "different_targets": int(rows["target"].nunique()),
                 "largest_recording_share": round(float(per_video.iloc[0] / len(rows)), 3), "effective_recordings": round(effective(per_video), 1),
                 "imbalance_ratio": round(max(s["samples"] for s in support.values()) / min(s["samples"] for s in support.values()), 1),
                 "classes": support}
        if quality is not None:
            joined = rows.merge(quality, left_on=["video_id", "timestamp_sec"], right_on=["key_video", "timestamp_sec"], how="left", suffixes=("", "_q"))
            entry["without_quality_row"] = int(joined["mean"].isna().sum())
            flags = {name: int(joined[name].fillna(False).astype(bool).sum()) for name in QUALITY_RULES}
            entry["quality_flags"] = flags
            entry["images_by_flag_meaning"] = {m: int(joined[list(f)].fillna(False).astype(bool).any(axis=1).sum()) for m, f in FLAG_MEANING.items()}
            if split == "train":
                entry["quality_flags_by_class"] = {
                    name: {flag: round(float(part[flag].fillna(False).astype(bool).mean()), 4) for flag in QUALITY_RULES}
                    for name, part in joined.explode("classes").groupby("classes")} if task != "triplets" else None
                same = (joined["run"] == joined["run"].shift()) & (joined["timestamp_sec"] == joined["timestamp_sec"].shift() + 1)
                entry["near_copies"] = {f"change_under_{limit}": int((same & (joined["change"] >= 0) & (joined["change"] < limit)).sum())
                                        for limit in (1, 2, 4)}
        if split == "train":
            length = rows.groupby("video_id")["timestamp_sec"].transform("max") + 1
            rows["part_of_operation"] = (10 * rows["timestamp_sec"] / length).astype(int).clip(0, 9)
            rows["all"] = 0
            entry["guess_without_image"] = {"commonest_target": round(left_out_accuracy(rows, "all"), 3),
                                            "time_in_operation": round(left_out_accuracy(rows, "part_of_operation"), 3)}
            count = Counter(long["classes"])
            rarest = np.array([max(1 / count[c] for c in names) for names in rows["classes"]])
            pair = Counter((v, c) for v, names in zip(rows["video_id"], rows["classes"]) for c in names)
            holders = Counter(c for _, c in pair)
            by_pair = np.array([max(1 / (pair[v, c] * holders[c]) for c in names) for v, names in zip(rows["video_id"], rows["classes"])])
            options = {"as_is": np.ones(len(rows)), "class": rarest, "square_root_of_class": np.sqrt(rarest),
                       "class_and_recording": by_pair, "run": 1 / rows.groupby("run")["run"].transform("size").to_numpy(),
                       "every_4th_second": (rows["timestamp_sec"] % 4 == 0).astype(float).to_numpy()}
            entry["sampling"] = {name: {k: round(v, 4) for k, v in composition(rows, w, task, len(rows)).items()} for name, w in options.items()}
            if task in ("phase", "action"):
                root = {c: n ** -0.5 for c, n in count.items()}
                scale = len(root) / sum(root.values())
                entry["loss_weights_square_root"] = {c: round(w * scale, 3) for c, w in sorted(root.items())}
            if task == "tools":
                entry["positive_weights_capped"] = {c: round(min(20.0, (len(rows) - n) / n), 2) for c, n in sorted(count.items()) if c != "none"}
        result[split] = entry
    classes = set(result["train"]["classes"]) | set(result["val"]["classes"])
    def share(split: str, name: str) -> float:
        entry = result[split]["classes"]
        return entry.get(name, {"samples": 0})["samples"] / sum(c["samples"] for c in entry.values())
    result["train_validation_distance"] = round(sum(abs(share("train", c) - share("val", c)) for c in classes) / 2, 4)
    result["only_in_validation"] = sorted(classes - set(result["train"]["classes"]), key=str)
    result["only_in_training"] = sorted(classes - set(result["val"]["classes"]), key=str)
    if task == "triplets":
        few = [c for c, s in result["train"]["classes"].items() if s["recordings"] < 3]
        result["absent_from_both"] = sorted(set(range(100)) - {int(c) for c in classes})
        result["training_classes_in_under_3_recordings"] = sorted(map(int, few))
    return result


def phase_and_tools(views: Path) -> dict[str, object]:
    """Order, length and gaps of the training phases, and what the tool vectors look like."""
    phase = pd.DataFrame(read_view(views / "view_phase.csv", "train"))
    phase["timestamp_sec"] = phase["timestamp_sec"].astype(int)
    phase = phase.sort_values(["video_id", "timestamp_sec"]).reset_index(drop=True)
    phase["run"] = runs(phase)
    parts = phase.groupby("run").agg(video=("video_id", "first"), target=("target", "first"), size=("target", "size"))
    same = parts["video"] == parts["video"].shift(-1)
    steps = Counter(zip(parts["target"][same], parts["target"].shift(-1)[same]))
    gaps = sum(int((g["timestamp_sec"].diff().dropna() != 1).sum()) for _, g in phase.groupby("video_id"))
    tools = pd.DataFrame(read_view(views / "view_tools.csv", "train"))
    return {"phase_transitions": {f"{a}>{b}": n for (a, b), n in sorted(steps.items())},
            "backward_transitions": sum(n for (a, b), n in steps.items() if int(b) < int(a)),
            "runs_under_5_seconds": int((parts["size"] < 5).sum()), "seconds_missing_inside_recordings": gaps,
            "recordings_without_a_phase": {str(p): phase["video_id"].nunique() - int(phase.loc[phase["target"] == str(p), "video_id"].nunique()) for p in range(7)},
            "tool_seconds_with_no_tool": int((tools["target"] == "0;0;0;0;0;0;0").sum()),
            "tool_seconds_with_4_or_more": int((tools["target"].str.count("1") >= 4).sum())}


def action_against_tools(views: Path) -> dict[str, object]:
    """Which tools are marked during each action, by training recording. Disagreement is not an error by itself."""
    tools = {(r["video_id"], r["timestamp_sec"]): r["target"].split(";") for r in read_view(views / "view_tools.csv", "train")}
    expect = {"0": (2, 1, 3), "2": (3,), "3": (5,), "4": (1, 2), "5": (4,)}  # Tools that can do the action.
    counts: dict[str, Counter] = defaultdict(Counter)
    videos: dict[str, Counter] = defaultdict(Counter)
    for row in read_view(views / "view_action.csv", "train"):
        vector = tools.get((row["video_id"], row["timestamp_sec"]))
        action = row["target"]
        if vector is None or action not in expect:
            continue
        fits = any(vector[i] == "1" for i in expect[action])
        counts[action]["fits" if fits else "no_tool_marked" if "1" not in vector else "other_tools_only"] += 1
        videos[row["video_id"]]["fits" if fits else "misfit"] += 1
    share = {v: round(c["misfit"] / sum(c.values()), 3) for v, c in videos.items()}
    return {"by_action": {a: dict(c) for a, c in sorted(counts.items())},
            "misfit_share_by_training_recording": dict(sorted(share.items(), key=lambda x: -x[1])[:12]),
            "median_misfit_share": float(np.median(list(share.values())))}


def two_structures(v11: Path, weak: Path, quality: pd.DataFrame) -> dict[str, object]:
    """Support of the inactive candidate under several label policies, and signs of label noise. Training and validation."""
    rows = pd.read_csv(weak / "weak_candidate_rows.csv")
    rows = rows.merge(quality.drop(columns=["split", "video_id"]), left_on=["video_id", "timestamp_sec"], right_on=["key_video", "timestamp_sec"], how="left")
    unmeasured = int(rows["mean"].isna().sum())
    if unmeasured:
        raise ValueError(f"{unmeasured} candidate images were not measured")
    rows["at"] = rows.groupby("segment_id").cumcount()
    rows["left"] = rows.groupby("segment_id")["at"].transform("max") - rows["at"]
    bad = rows[[*FLAG_MEANING["no_view"], *FLAG_MEANING["poor_view"]]].any(axis=1)
    rows["cut"] = (rows["at"] > 0) & rows["fast_change"]
    cuts = rows.groupby("segment_id")["cut"].transform("sum")
    policies = {
        "all_seconds": pd.Series(True, rows.index), "trim_1_each_side": (rows["at"] >= 1) & (rows["left"] >= 1),
        "trim_2_each_side": (rows["at"] >= 2) & (rows["left"] >= 2), "without_flagged_images": ~bad,
        "segments_without_a_fast_change": cuts == 0,
        "at_most_16_evenly_spaced": rows["at"] == (((rows["at"] * 16 // (rows["at"] + rows["left"] + 1)) * (rows["at"] + rows["left"] + 1) + 15) // 16),
        "one_middle_second": rows["at"] == (rows["at"] + rows["left"]) // 2,
    }
    policies["trim_1_and_no_flag"] = policies["trim_1_each_side"] & ~bad
    table = {}
    for name, keep in policies.items():
        chosen = rows[keep]
        table[name] = {f"{split}/{grade}": {"seconds": len(g), "segments": int(g["segment_id"].nunique()), "operations": int(g["video_id"].nunique())}
                       for (split, grade), g in chosen.groupby(["split", "weak_label"])}
    train = rows[rows["split"] == "train"]
    lengths = train.groupby("segment_id").agg(n=("at", "size"), grade=("weak_label", "first"), video=("video_id", "first"), cuts=("cut", "sum"))
    top = lengths.groupby("video")["n"].sum().sort_values(ascending=False)
    manifest = pd.read_csv(v11 / "manifest_two_structures_v1.csv", usecols=["video_id", "split", "source_type", "observed_grade"])
    pool = manifest[manifest["split"].isin(["train", "val"])].groupby(["split", "source_type"]).agg(seconds=("video_id", "size"), operations=("video_id", "nunique"))
    ledger = pd.read_csv(v11 / "segment_ledger_v1_1.csv")
    mixed = ledger[(ledger["project_split"] == "train") & ledger["disposition"].isin(["explicit_cvs", "explicit_zero"])].groupby("video_id")["two_structures"].nunique()
    contested = pd.read_csv(v11 / "contested_seconds_v1_1.csv")
    return {
        "policies": table, "training_quality_flags": {c: int(train[c].fillna(False).sum()) for c in QUALITY_RULES},
        "training_flagged_seconds": int(bad[train.index].sum()),
        "training_seconds_by_flag_meaning": {m: int(train[list(f)].any(axis=1).sum()) for m, f in FLAG_MEANING.items()},
        "segment_seconds": {str(g): [float(x) for x in np.percentile(p["n"], (0, 25, 50, 75, 100))] for g, p in lengths.groupby("grade")},
        "segments_with_a_fast_change": {str(g): f"{int((p['cuts'] > 0).sum())} of {len(p)}" for g, p in lengths.groupby("grade")},
        "effective_operations": round(effective(top), 1), "largest_operation_share": round(float(top.iloc[0] / top.sum()), 3),
        "largest_five_operations_share": round(float(top.iloc[:5].sum() / top.sum()), 3),
        "training_operations_by_number_of_different_grades": {str(k): int(v) for k, v in mixed.value_counts().items()},
        "all_labelled_seconds_by_source": {f"{a}/{b}": {"seconds": int(r["seconds"]), "operations": int(r["operations"])} for (a, b), r in pool.iterrows()},
        "contested_seconds": int((contested["project_split"] != "test").sum()),
    }


def overlap_options(v11: Path) -> dict[str, object]:
    """What the overlapping review segments would give if only their contested seconds were left out.

    A second that belongs to both an explicit zero and an all-zero segment is counted as explicit zero.
    """
    ledger = pd.read_csv(v11 / "segment_ledger_v1_1.csv")
    contested = pd.read_csv(v11 / "contested_seconds_v1_1.csv")
    every = {(v, s) for v, s in zip(contested["video_id"], contested["timestamp_sec"])}
    fight = {(v, s) for v, s, d in zip(contested["video_id"], contested["timestamp_sec"], contested["has_grade_disagreement"]) if d}
    rows = ledger[(ledger["disposition"] == "excluded_overlap") & ledger["project_split"].isin(["train", "val"]) & (ledger["clock_valid"] == 1)]
    result: dict[str, object] = {"contested_seconds": {}, "options": {}}
    for split, part in contested[contested["project_split"] != "test"].groupby("project_split"):
        result["contested_seconds"][split] = {"all": len(part), "with_different_grades": int(part["has_grade_disagreement"].sum())}
    for name, drop in (("drop_every_contested_second", every), ("drop_only_seconds_with_different_grades", fight)):
        table: dict[str, dict[str, set]] = {}
        for r in rows.itertuples():
            stop = r.end_sec + 1
            if not pd.isna(r.clip_start_frame):
                stop = min(stop, -(-int(r.clip_start_frame) // 25))
            all_zero = r.two_structures == 0 and r.total_score == 0
            key = f"{r.project_split}/{'all_zero' if all_zero else int(r.two_structures)}"
            cell = table.setdefault(key, {"seconds": set(), "segments": set(), "operations": set()})
            keep = {(r.video_id, s) for s in range(r.start_sec, stop)} - drop
            if len(keep) >= 3:
                cell["seconds"] |= keep
                cell["segments"].add(r.segment_id)
                cell["operations"].add(r.video_id)
        for split in ("train", "val"):
            if f"{split}/all_zero" in table and f"{split}/0" in table:
                table[f"{split}/all_zero"]["seconds"] -= table[f"{split}/0"]["seconds"]
        result["options"][name] = {k: {n: len(v) for n, v in cell.items()} for k, cell in sorted(table.items())}
    return result


def t50_against_cholec80(t50_zip: Path, views: Path) -> dict[str, object]:
    """Compare the phase and tools stored in CholecT50 with Cholec80 at whole-second shifts, training only.

    Agreement is highest at shift 0 when a key and a second name the same moment.
    """
    phase = {(r["video_id"], int(r["timestamp_sec"])): int(r["target"]) for r in read_view(views / "view_phase.csv", "train")}
    tools = {(r["video_id"], int(r["timestamp_sec"])): r["target"].split(";") for r in read_view(views / "view_tools.csv", "train")}
    videos = {v for v, _ in phase}
    hits: dict[int, Counter] = {s: Counter() for s in range(-3, 4)}
    with zipfile.ZipFile(t50_zip) as archive:
        for name in archive.namelist():
            match = re.fullmatch(r"CholecT50/labels/VID(\d+)\.json", name)
            video = f"video{match.group(1)}" if match else ""
            if video not in videos:
                continue
            for key, instances in json.loads(archive.read(name))["annotations"].items():
                steps = {int(i[14]) for i in instances if len(i) > 14 and int(i[14]) >= 0}
                marked = {int(i[1]) for i in instances if 0 <= int(i[1]) < 6}
                for shift, count in hits.items():
                    here = (video, int(key) + shift)
                    if len(steps) == 1 and here in phase:
                        count["phase"] += phase[here] in steps
                        count["phase_n"] += 1
                    if here in tools:
                        count["tools"] += marked == {i for i, b in enumerate(tools[here][:6]) if b == "1"}
                        count["tools_n"] += 1
    return {str(s): {"phase_agreement": round(c["phase"] / max(1, c["phase_n"]), 4), "same_six_tools": round(c["tools"] / max(1, c["tools_n"]), 4),
                     "seconds": c["phase_n"]} for s, c in hits.items()}


def extra_recordings(v21: Path) -> dict[str, object]:
    """What the five CholecT50 recordings outside Cholec80 would add to triplet training."""
    base, extra = defaultdict(set), defaultdict(set)
    n_base, n_extra = Counter(), Counter()
    with (v21 / "manifest_multitask_v2.csv").open(encoding="utf-8", newline="") as handle:
        for r in csv.DictReader(handle):
            if r["split"] == "train" and r["has_triplets"] == "1" and r["surgery_hold"] == "0":
                videos, count = (extra, n_extra) if r["domain"] == "cholect50_extra" else (base, n_base)
                for c in r["triplet_ids"].split(";"):
                    videos[int(c)].add(r["video_id"])
                    count[int(c)] += 1
                count["rows"] += 1
    total = lambda n: sum(v for k, v in n.items() if k != "rows")
    distance = sum(abs(n_base[c] / total(n_base) - n_extra[c] / total(n_extra)) for c in range(100)) / 2
    after = {c: base[c] | extra[c] for c in range(100)}
    return {"rows_now": n_base["rows"], "rows_added": n_extra["rows"], "classes_now": len([c for c in base if base[c]]),
            "classes_added": sorted(c for c in extra if extra[c] and not base[c]),
            "classes_under_3_recordings_now": sum(0 < len(base[c]) < 3 for c in range(100)),
            "classes_under_3_recordings_after": sum(0 < len(after[c]) < 3 for c in range(100)),
            "classes_that_reach_3_recordings": sorted(c for c in range(100) if 0 < len(base[c]) < 3 <= len(after[c])),
            "class_distribution_distance": round(distance, 4), "different_classes_in_the_five": len([c for c in extra if extra[c]])}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--views-dir", type=Path, required=True)
    parser.add_argument("--v1-1-dir", type=Path, required=True)
    parser.add_argument("--weak-dir", type=Path, required=True)
    parser.add_argument("--v2-1-dir", type=Path, required=True)
    parser.add_argument("--quality", type=Path, required=True, help="Output of measure_image_quality.py on the Cholec80 cache")
    parser.add_argument("--t50-quality", type=Path, help="The same for the small CholecT50 cache")
    parser.add_argument("--t50-zip", type=Path, help="Original CholecT50 ZIP, read for its labels only")
    parser.add_argument("--out", type=Path, required=True, help="Private JSON file")
    args = parser.parse_args()
    ensure_safe_output_dir(args.out.parent).mkdir(parents=True, exist_ok=True)
    quality, limits = quality_table(args.quality)
    quality["key_video"] = quality["video_id"]
    report: dict[str, object] = {"quality_rules": {k: v[0] for k, v in QUALITY_RULES.items()}, "flag_meaning": FLAG_MEANING, "training_percentiles": limits,
                                 "images": {s: {"images": len(g), **{f: int(g[f].sum()) for f in QUALITY_RULES},
                                                **{m: int(g[list(f)].any(axis=1).sum()) for m, f in FLAG_MEANING.items()}} for s, g in quality.groupby("split")}}
    train = quality[quality["split"] == "train"]
    by_video = train.groupby("video_id")[list(QUALITY_RULES)].mean()
    report["flags_concentrated_in"] = {f: {v: round(float(x), 3) for v, x in by_video[f].sort_values(ascending=False).head(3).items()} for f in QUALITY_RULES}
    exact = train.groupby("dhash").size()
    report["training_images_sharing_a_64_bit_hash"] = int(exact[exact > 1].sum())
    across = train.groupby("dhash")["video_id"].nunique()
    report["hashes_shared_by_different_recordings"] = int((across > 1).sum())
    t50 = None
    if args.t50_quality:
        t50, report["t50_training_percentiles"] = quality_table(args.t50_quality)
        t50["key_video"] = [f"video{v[3:]}" if s != "extra" else v for v, s in zip(t50["video_id"], t50["split"])]
        report["t50_images"] = {s: {"images": len(g), **{f: int(g[f].sum()) for f in QUALITY_RULES},
                                                **{m: int(g[list(f)].any(axis=1).sum()) for m, f in FLAG_MEANING.items()}} for s, g in t50.groupby("split")}
    report["tasks"] = {task: describe(task, args.views_dir / f"view_{task}.csv", t50 if task == "triplets" else quality)
                       for task in TASKS if task != "cvs"}
    report["phase_and_tools"] = phase_and_tools(args.views_dir)
    report["action_against_tools"] = action_against_tools(args.views_dir)
    report["two_structures"] = two_structures(args.v1_1_dir, args.weak_dir, quality)
    report["overlap_options"] = overlap_options(args.v1_1_dir)
    if args.t50_zip:
        report["t50_labels_against_cholec80_by_shift"] = t50_against_cholec80(args.t50_zip, args.views_dir)
    report["extra_recordings"] = extra_recordings(args.v2_1_dir)
    args.out.write_text(json.dumps(report, indent=1, default=str) + "\n", encoding="utf-8")
    flagged = args.out.with_name("quality_flags.csv.gz")
    with gzip.open(flagged, "wt", encoding="utf-8", newline="") as handle:
        keep = quality.loc[quality[list(QUALITY_RULES)].any(axis=1), ["video_id", "timestamp_sec", "split", *QUALITY_RULES]]
        keep.astype({f: int for f in QUALITY_RULES}).to_csv(handle, index=False, lineterminator="\n")
    print("written", args.out, flagged, len(keep))


if __name__ == "__main__":
    main()
