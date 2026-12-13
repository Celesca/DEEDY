#!/usr/bin/env python3
"""Summarize the main grid in results/: one table per question, as Markdown.

Per run and fold:
  HV train / HV test  hypervolume of the training front and of the same
                      solutions re-scored on the held-out campaign (their own
                      non-dominated subset), reference point (1, 1)
  overfit             1 - m/|P|, m = training-front solutions that stay
                      non-dominated on the held-out campaign (Read et al. 2016)
  picked              the solution with the lowest train f1 + f2, scored on
                      the held-out campaign, against the hand-set baseline
Algorithms are compared with a two-sided Wilcoxon rank-sum test on the per-run
mean test HV across folds.
"""

from __future__ import annotations

import argparse
import json
import statistics
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from pymoo.indicators.hv import HV
from pymoo.util.nds.non_dominated_sorting import NonDominatedSorting
from scipy.stats import ranksums

HERE = Path(__file__).parent
HYPERVOLUME = HV(ref_point=np.array([1.0, 1.0]))
FOLDS = 5
CONDITIONS = ("base", "kol", "worst", "ival")


def front(points: np.ndarray) -> np.ndarray:
    return points[NonDominatedSorting().do(points, only_non_dominated_front=True)]


def fold_metrics(fold: dict) -> dict:
    train = np.array([[p["train_f1"], p["train_f2"]] for p in fold["pareto"]])
    test = np.array([[p["test"]["f1"], p["test"]["f2"]] for p in fold["pareto"]])
    kept = NonDominatedSorting().do(test, only_non_dominated_front=True)
    pick = min(fold["pareto"], key=lambda p: p["val_f1"] + p["val_f2"] if "val_f1" in p
               else p["train_f1"] + p["train_f2"])
    hand = fold["baseline_hand_set"]
    return {
        "hv_train": float(HYPERVOLUME(front(train))),
        "hv_test": float(HYPERVOLUME(front(test))),
        "overfit": 1 - len(kept) / len(test),
        "pick_f1": pick["test"]["f1"], "pick_f2": pick["test"]["f2"],
        "hand_f1": hand["f1"], "hand_f2": hand["f2"],
        "best_test_f1": float(test[:, 0].min()),
        "hv_hand": float(HYPERVOLUME(np.array([[hand["f1"], hand["f2"]]]))),
        "kol": pick.get("kol"),
    }


def load(results: Path) -> dict:
    """{(condition, algorithm): {run: [fold metrics...]}} for complete runs only."""
    out: dict = defaultdict(dict)
    for path in sorted(results.glob("*_run*.jsonl")):
        condition, algorithm, run = path.stem.rsplit("_", 2)
        if condition not in CONDITIONS:
            continue
        folds = [json.loads(line) for line in path.open(encoding="utf-8")]
        if len(folds) == FOLDS:
            out[(condition, algorithm)][int(run.removeprefix("run"))] = [fold_metrics(f) for f in folds]
    return out


def mean_sd(values) -> str:
    values = list(values)
    sd = statistics.stdev(values) if len(values) > 1 else 0.0
    return f"{statistics.fmean(values):.3f} ± {sd:.3f}"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, default=HERE / "results")
    parser.add_argument("--output", type=Path, default=HERE / "results" / "summary.md")
    args = parser.parse_args()
    data = load(args.results)
    lines = ["# Main grid summary", ""]

    lines += ["## Hypervolume and overfitting (mean ± sd over runs, folds averaged per run)", "",
              "| condition | algorithm | runs | HV train | HV test | overfit |", "|---|---|---|---|---|---|"]
    per_run_hv: dict = {}
    hand = [statistics.fmean(f["hv_hand"] for f in folds)
            for runs in data.values() for folds in runs.values()]
    if hand:
        lines.append(f"| hand-set | (single point) | — | — | {statistics.fmean(hand):.3f} | — |")
    for (condition, algorithm), runs in sorted(data.items()):
        agg = {k: [statistics.fmean(f[k] for f in folds) for folds in runs.values()]
               for k in ("hv_train", "hv_test", "overfit")}
        per_run_hv[(condition, algorithm)] = agg["hv_test"]
        lines.append(f"| {condition} | {algorithm} | {len(runs)} | {mean_sd(agg['hv_train'])} | "
                     f"{mean_sd(agg['hv_test'])} | {mean_sd(agg['overfit'])} |")

    lines += ["", "## Wilcoxon rank-sum on per-run test HV (p-values)", ""]
    for condition in CONDITIONS:
        algorithms = sorted(a for c, a in per_run_hv if c == condition)
        if not algorithms:
            continue
        lines += [f"**{condition}**", "", "| | " + " | ".join(algorithms) + " |",
                  "|---|" + "---|" * len(algorithms)]
        for a in algorithms:
            cells = []
            for b in algorithms:
                x, y = per_run_hv[(condition, a)], per_run_hv[(condition, b)]
                cells.append("—" if a == b else f"{ranksums(x, y).pvalue:.3g}")
            lines.append(f"| {a} | " + " | ".join(cells) + " |")
        lines.append("")
    for variant in CONDITIONS[1:]:
        for algorithm in sorted({a for _, a in per_run_hv}):
            if ("base", algorithm) in per_run_hv and (variant, algorithm) in per_run_hv:
                x, y = per_run_hv[(variant, algorithm)], per_run_hv[("base", algorithm)]
                lines.append(f"- {variant} vs base, {algorithm}: test HV {statistics.fmean(x):.3f} vs "
                             f"{statistics.fmean(y):.3f}, p = {ranksums(x, y).pvalue:.3g}")

    lines += ["", "## Held-out campaign: picked solution vs hand-set (mean over runs)", "",
              "| condition | algorithm | fold | hand f1 | picked f1 | best-on-front f1 | hand f2 | picked f2 |",
              "|---|---|---|---|---|---|---|---|"]
    for (condition, algorithm), runs in sorted(data.items()):
        if algorithm != "nsga2":
            continue
        first = next(iter(runs.values()))
        for i in range(len(first)):
            rows = [folds[i] for folds in runs.values()]
            name = json.loads((args.results / f"{condition}_{algorithm}_run{next(iter(runs))}.jsonl")
                              .read_text(encoding="utf-8").splitlines()[i])["held_out"]
            lines.append(
                f"| {condition} | {algorithm} | {name.replace('|', '/')} | {rows[0]['hand_f1']:.3f} | "
                f"{statistics.fmean(r['pick_f1'] for r in rows):.3f} | "
                f"{statistics.fmean(r['best_test_f1'] for r in rows):.3f} | {rows[0]['hand_f2']:.3f} | "
                f"{statistics.fmean(r['pick_f2'] for r in rows):.3f} |")

    kol_runs = [f["kol"] for (c, _), runs in data.items() if c == "kol"
                for folds in runs.values() for f in folds if f["kol"]]
    if kol_runs:
        lines += ["", f"## KOL configuration of picked solutions ({len(kol_runs)} run-folds)", ""]
        for axis in ("grounding", "language", "stance", "model"):
            counts = Counter(k[axis] for k in kol_runs)
            lines.append(f"- {axis}: " + ", ".join(f"{v} {n}" for v, n in counts.most_common()))
        gains = [k["gain"] for k in kol_runs]
        lines.append(f"- gain: {mean_sd(gains)}")

    args.output.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {args.output}")


if __name__ == "__main__":
    main()
