#!/usr/bin/env python3
"""Pareto-front scatter plots for the main grid (PNG + PDF in results/figures/).

fronts_<condition>.png  one panel per held-out campaign: for each algorithm, the
                        non-dominated set of all its runs' solutions re-scored
                        on that campaign, with the hand-set baseline marked
overfit_<condition>.png one panel per held-out campaign, NSGA-II run 1: the
                        training front against the same solutions on the
                        held-out campaign, joined per solution
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from pymoo.util.nds.non_dominated_sorting import NonDominatedSorting  # noqa: E402

HERE = Path(__file__).parent
# Validated categorical slots 1-4 (dataviz reference palette); shapes double the
# encoding because three slots sit below 3:1 contrast on white.
STYLE = {
    "nsga2": ("NSGA-II", "#257de0", "o"),
    "moead": ("MOEA/D", "#f47230", "s"),
    "smsemoa": ("SMS-EMOA", "#00b894", "^"),
    "random": ("Random search", "#f2a600", "D"),
}
TEXT, MUTED, GRID = "#191919", "#666666", "#e6e6e6"
plt.rcParams.update({
    "font.family": ["Tahoma", "Leelawadee UI", "DejaVu Sans"],
    "font.size": 9, "axes.edgecolor": MUTED, "axes.labelcolor": TEXT,
    "xtick.color": MUTED, "ytick.color": MUTED, "axes.titlesize": 9,
})


def load(results: Path, condition: str) -> dict:
    """{algorithm: [[fold dicts] per run]} for complete runs."""
    out: dict = {}
    for algorithm in STYLE:
        runs = []
        for path in sorted(results.glob(f"{condition}_{algorithm}_run*.jsonl")):
            folds = [json.loads(line) for line in path.open(encoding="utf-8")]
            if len(folds) == 5:
                runs.append(folds)
        if runs:
            out[algorithm] = runs
    return out


def nd(points: np.ndarray) -> np.ndarray:
    front = points[NonDominatedSorting().do(points, only_non_dominated_front=True)]
    return front[np.argsort(front[:, 0])]


def style_axes(ax, title: str) -> None:
    ax.set_title(title, color=TEXT, loc="left")
    ax.grid(color=GRID, linewidth=0.6)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)


def plot_fronts(data: dict, condition: str, out: Path) -> None:
    folds = [f["held_out"] for f in next(iter(data.values()))[0]]
    fig, axes = plt.subplots(1, len(folds), figsize=(3.0 * len(folds), 3.2), sharey=True)
    for i, (ax, name) in enumerate(zip(axes, folds)):
        for algorithm, runs in data.items():
            label, color, marker = STYLE[algorithm]
            points = np.array([[p["test"]["f1"], p["test"]["f2"]]
                               for run in runs for p in run[i]["pareto"]])
            ax.scatter(points[:, 0], points[:, 1], s=6, color=color, alpha=0.12, linewidths=0)
            front = nd(points)
            ax.step(front[:, 0], front[:, 1], where="post", color=color, linewidth=1.5)
            ax.scatter(front[:, 0], front[:, 1], s=22, color=color, marker=marker,
                       edgecolors="white", linewidths=0.8, label=label, zorder=3)
        hand = runs[0][i]["baseline_hand_set"]
        ax.scatter([hand["f1"]], [hand["f2"]], s=60, marker="X", color=TEXT,
                   edgecolors="white", linewidths=0.8, zorder=4, label="Hand-set (paper)")
        style_axes(ax, f"Held out: {name}")
        ax.set_xlabel("f1  sentiment JSD (held-out)")
    axes[0].set_ylabel("f2  cascade-shape error (held-out)")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=len(labels), frameon=False,
               bbox_to_anchor=(0.5, 1.02))
    runs_n = len(next(iter(data.values())))
    fig.text(0.01, -0.04, f"Condition: {condition}. Faint dots: every Pareto solution from {runs_n} "
             "runs per algorithm, re-scored on the held-out campaign; lines: their non-dominated set. "
             "Lower-left is better.", color=MUTED, fontsize=8)
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    for ext in ("png", "pdf"):
        fig.savefig(out / f"fronts_{condition}.{ext}", dpi=200, bbox_inches="tight")
    plt.close(fig)


def plot_overfit(data: dict, condition: str, out: Path) -> None:
    run = data["nsga2"][0]
    fig, axes = plt.subplots(1, len(run), figsize=(3.0 * len(run), 3.2), sharey=True)
    color = STYLE["nsga2"][1]
    for ax, fold in zip(axes, run):
        for p in fold["pareto"]:
            ax.plot([p["train_f1"], p["test"]["f1"]], [p["train_f2"], p["test"]["f2"]],
                    color=GRID, linewidth=0.8, zorder=1)
        train = np.array([[p["train_f1"], p["train_f2"]] for p in fold["pareto"]])
        test = np.array([[p["test"]["f1"], p["test"]["f2"]] for p in fold["pareto"]])
        ax.scatter(train[:, 0], train[:, 1], s=22, facecolors="white", edgecolors=color,
                   linewidths=1.2, label="Training front (4 campaigns)", zorder=2)
        ax.scatter(test[:, 0], test[:, 1], s=22, color=color, edgecolors="white",
                   linewidths=0.8, label="Same solutions, held-out campaign", zorder=3)
        hand = fold["baseline_hand_set"]
        ax.scatter([hand["f1"]], [hand["f2"]], s=60, marker="X", color=TEXT,
                   edgecolors="white", linewidths=0.8, zorder=4, label="Hand-set (paper)")
        style_axes(ax, f"Held out: {fold['held_out']}")
        ax.set_xlabel("f1  sentiment JSD")
    axes[0].set_ylabel("f2  cascade-shape error")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=3, frameon=False, bbox_to_anchor=(0.5, 1.02))
    fig.text(0.01, -0.04, f"Condition: {condition}, NSGA-II run 1. Grey segments join each solution's "
             "training score to its held-out score.", color=MUTED, fontsize=8)
    fig.tight_layout(rect=(0, 0, 1, 0.93))
    for ext in ("png", "pdf"):
        fig.savefig(out / f"overfit_{condition}.{ext}", dpi=200, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--results", type=Path, default=HERE / "results")
    args = parser.parse_args()
    out = args.results / "figures"
    out.mkdir(parents=True, exist_ok=True)
    for condition in ("base", "kol", "worst", "ival"):
        data = load(args.results, condition)
        if not data:
            continue
        plot_fronts(data, condition, out)
        if "nsga2" in data:
            plot_overfit(data, condition, out)
        print(f"{condition}: {', '.join(f'{a} {len(r)} runs' for a, r in data.items())}")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
