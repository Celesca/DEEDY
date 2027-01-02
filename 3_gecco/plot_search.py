#!/usr/bin/env python3
"""Export optimizer traces from a GECCO study report."""

import argparse
import json
from pathlib import Path


def plot_summary(summary, output):
    from matplotlib import pyplot as plt

    legend = {"ga": ("Genetic algorithm", "#0072B2"), "random": ("Random search", "#D55E00"),
              "local": ("Coordinate search", "#009E73")}
    figure, (evaluations, spend) = plt.subplots(1, 2, figsize=(8.4, 3.4),
                                                sharey=True, layout="constrained")
    for method, result in summary.items():
        label, color = legend[method]
        rows = result["checkpoints"]
        x = [row["evaluations"] for row in rows]
        y = [row["median_fitness"] for row in rows]
        low, high = zip(*(row["fitness_iqr"] for row in rows))
        evaluations.plot(x, y, color=color, marker="o", label=label)
        evaluations.fill_between(x, low, high, color=color, alpha=0.16, linewidth=0)
        costs = [row["median_total_known_cost"] for row in rows]
        if any(costs):
            spend.plot(costs, y, color=color, marker="o")
            spend.fill_between(costs, low, high, color=color, alpha=0.16, linewidth=0)
    evaluations.set(xlabel="Candidate evaluations", ylabel="Best calibration fitness (lower is better)")
    evaluations.legend(frameon=False, loc="best")
    spend.set(xlabel="Median reported spend including selection (USD)")
    if not spend.lines:
        spend.text(0.5, 0.5, "No billed inference reported", transform=spend.transAxes,
                   ha="center", va="center")
        spend.set_xticks([])
    else:
        spend.ticklabel_format(axis="x", style="sci", scilimits=(-2, 3))
    for axis in (evaluations, spend):
        axis.grid(axis="y", alpha=0.24)
        axis.set_axisbelow(True)
    figure.savefig(output, dpi=180, bbox_inches="tight")
    plt.close(figure)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("output", type=Path, help="output path, for example optimizer.pdf")
    args = parser.parse_args()
    try:
        summary = json.loads(args.report.read_text(encoding="utf-8"))["search_summary"]
        if not summary:
            raise ValueError("report has no optimizer traces")
        plot_summary(summary, args.output)
    except ModuleNotFoundError:
        parser.error("install matplotlib to export a study plot")
    except (KeyError, ValueError, OSError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
