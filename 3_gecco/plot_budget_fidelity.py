#!/usr/bin/env python3
"""Plot fidelity, cost-efficient budgets, and volume from a scored sweep."""

import argparse
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.colors import TwoSlopeNorm
from matplotlib.ticker import PercentFormatter


LOSSES = (
    ("group_loss", "Cohort", "#17669a", "o"),
    ("system_loss", "System", "#a84b16", "s"),
    ("fitness", "Combined", "#343a40", "D"),
)


def format_budget_axis(axis, slots, window="Day 2"):
    axis.set_xlim(-0.03, 1.03)
    axis.set_xticks([0, 0.25, 0.5, 0.75, 1])
    axis.xaxis.set_major_formatter(PercentFormatter(1, decimals=0))
    axis.set_xlabel(f"Share of {slots} {window} slots routed to GLM")


def save_figure(fig, output):
    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output.with_suffix(".pdf"))
    fig.savefig(output.with_suffix(".png"), dpi=220)
    plt.close(fig)


def plot_all_topics(report, metadata, output):
    slots = report["configuration"]["simulation"]["slots"]
    points = report["all_topics"]["points"]
    budgets = [point["calls"] for point in points]
    shares = [budget / slots for budget in budgets]
    topics = report["topics"]
    labels = {
        "american-eagle-sydney-sweeney-has-great-jeans": "American Eagle jeans campaign",
        "kendrick-lamar-super-bowl-lix-halftime-show": "Kendrick Lamar Super Bowl LIX",
        "nintendo-switch-2-reveal-and-pricing": "Nintendo Switch 2",
        "psg-win-the-2025-and-2026-champions-league": "PSG Champions League wins",
    }
    titles = [labels.get(topic, metadata["coverage"][topic]["topic"]) for topic in topics]
    gains = [[entry["points"][0]["fitness"] - point["fitness"] for point in entry["points"][1:]]
             for entry in topics.values()]
    extent = max(abs(value) for row in gains for value in row) or 1
    plt.rcParams.update({"font.size": 9, "axes.spines.top": False, "axes.spines.right": False,
                         "pdf.fonttype": 42})
    fig, (axis, heat) = plt.subplots(1, 2, figsize=(10, 5), layout="constrained",
                                    gridspec_kw={"width_ratios": (1, 1.3)})
    for key, label, color, marker in LOSSES:
        axis.plot(shares, [point[key] for point in points], label=label, color=color,
                  marker=marker, markersize=4.5, linewidth=1.4)
    efficient = report["all_topics"]["pareto_calls"]
    nondominated = [point for point in points if point["calls"] in efficient]
    axis.scatter([point["calls"] / slots for point in nondominated],
                 [point["fitness"] for point in nondominated], facecolors="none",
                 edgecolors="#343a40", s=85, linewidths=0.9, label="Pareto-efficient", zorder=4)
    axis.set_title("a  Pooled loss across 20 topics", loc="left", fontweight="bold")
    axis.set_ylabel("Fidelity loss (lower is better)")
    format_budget_axis(axis, slots, window="launch-day")
    axis.grid(axis="y", color="#e5e7eb", linewidth=0.7)
    axis.set_axisbelow(True)
    axis.legend(frameon=False, loc="best", fontsize=8)
    image = heat.imshow(gains, cmap="RdBu", norm=TwoSlopeNorm(vmin=-extent, vcenter=0, vmax=extent),
                        aspect="auto", interpolation="nearest")
    heat.set_title("b  Gain over zero-call ABM by topic", loc="left", fontweight="bold")
    heat.set_xticks(range(len(budgets) - 1), budgets[1:])
    heat.set_yticks(range(len(titles)), titles, fontsize=8)
    heat.set_xlabel("Allocated GLM calls per rollout")
    heat.tick_params(length=0)
    fig.colorbar(image, ax=heat, shrink=0.76, label="Gain (positive is better)")
    save_figure(fig, output)


def plot_sweep(report, output):
    slots = report["configuration"]["simulation"]["slots"]
    comparison = report["comparison_events"]
    doomsday = report["doomsday"]
    panels = (comparison, doomsday)
    plt.rcParams.update({"font.size": 8.5, "axes.spines.top": False, "axes.spines.right": False,
                         "pdf.fonttype": 42})
    fig, axes = plt.subplots(2, 2, figsize=(7.2, 5.1), layout="constrained")
    loss_values = [point[key] for panel in panels for point in panel["points"] for key, *_ in LOSSES]
    padding = 0.08 * (max(loss_values) - min(loss_values)) or 0.01
    for axis, panel, title in zip(axes[0], panels, ("a  Four comparison topics", "b  Doomsday")):
        shares = [point["calls"] / slots for point in panel["points"]]
        for key, label, color, marker in LOSSES:
            axis.plot(shares, [point[key] for point in panel["points"]],
                      label=label, color=color, marker=marker, markersize=4, linewidth=1.4)
        knee = panel["knee"]["stable_calls"]
        if knee is not None:
            axis.axvline(knee / slots, color="#575757", linewidth=1, linestyle=":", label="Stable knee")
        axis.set_title(title, loc="left", fontweight="bold")
        axis.set_ylim(min(loss_values) - padding, max(loss_values) + padding)
        axis.set_ylabel("Fidelity loss (lower is better)")
        format_budget_axis(axis, slots)
        axis.legend(frameon=False, ncols=3, loc="upper left", fontsize=7)

    frontier = axes[1, 0]
    budgets = [point["calls"] for point in comparison["points"]]
    for is_efficient, marker, color, label in [
        (True, "o", "#17669a", "Pareto-efficient"), (False, "x", "#666666", "Dominated"),
    ]:
        marks = [(index, row) for row, panel in enumerate((doomsday, comparison))
                 for index, budget in enumerate(budgets)
                 if (budget in panel["pareto_calls"]) == is_efficient]
        frontier.scatter([x for x, _ in marks], [y for _, y in marks], label=label,
                         color=color, marker=marker, s=29, zorder=3)
    frontier.set_title("c  Pareto status by call budget", loc="left", fontweight="bold")
    frontier.set_xlabel("Allocated LLM calls per rollout")
    frontier.set_xticks(range(len(budgets)), budgets)
    frontier.set_yticks([0, 1], ["Doomsday", "Four topics"])
    frontier.set_ylim(-0.45, 1.75)
    frontier.legend(frameon=False, loc="upper center", ncols=2, fontsize=7)

    volume = axes[1, 1]
    for panel, label, color, marker in zip(panels, ("Four topics", "Doomsday"),
                                           ("#17669a", "#75518c"), ("o", "^")):
        volume.plot([point["calls"] / slots for point in panel["points"]],
                    [point["mean_log_volume_error"] for point in panel["points"]],
                    color=color, label=label, marker=marker, markersize=4, linewidth=1.4)
    volume.set_title("d  Message-volume error", loc="left", fontweight="bold")
    volume.set_ylabel("Mean absolute log-count error")
    format_budget_axis(volume, slots)
    volume.legend(frameon=False, loc="best", fontsize=7)
    for axis in axes.flat:
        axis.set_axisbelow(True)
        axis.grid(axis="y", color="#e5e7eb", linewidth=0.7)
    save_figure(fig, output)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("report", type=Path)
    cli.add_argument("output", type=Path, help="output basename for PDF and PNG")
    args = cli.parse_args()
    report = json.loads(args.report.read_text(encoding="utf-8"))
    if "all_topics" in report:
        audit = json.loads(args.report.with_name("audit.json").read_text(encoding="utf-8"))
        plot_all_topics(report, audit, args.output)
    else:
        plot_sweep(report, args.output)


if __name__ == "__main__":
    main()
