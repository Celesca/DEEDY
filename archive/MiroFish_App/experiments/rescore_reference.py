"""Recompute every reference-dependent paper number against a sentiment summary.

Generated sentiment shares and judge labels are stored per run, so changing the
authentic reference only changes JSD; no model is called. The non-generative
sweep (Table V) seeds its population from the reference, so it must be rerun
with run_paper_pilot.py first and its output directory passed as --sweep.

Usage (from MiroFish_App/):
  python -m experiments.rescore_reference --summary <summary.csv> [--sweep result_fullref]
"""

from __future__ import annotations

import argparse
import csv
import json
import statistics
from collections import defaultdict
from pathlib import Path

from archive.MiroFish_App.experiments.run_paper_pilot import js_distance

RESULTS = Path(__file__).parents[1] / "result"
ORDER = ("negative", "neutral", "positive")


def load_reference(path: Path) -> dict[str, tuple[float, float, float]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return {r["Topic"].strip(): tuple(float(r[f"{s.title()}_Ratio"]) for s in ORDER) for r in csv.DictReader(handle)}


def jsd(row: dict, ref: dict, prefix: str = "", suffix: str = "_share") -> float | None:
    shares = [row[f"{prefix}{s}{suffix}"] for s in ORDER]
    return js_distance(shares, ref[row["campaign"]]) if sum(shares) > 0 else None


def mean(values) -> float:
    values = [v for v in values if v is not None]
    return statistics.fmean(values) if values else float("nan")


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.open(encoding="utf-8") if line.strip()]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--summary", type=Path, required=True)
    parser.add_argument("--sweep", type=Path, default=None, help="run_paper_pilot output dir for Table V")
    parser.add_argument("--results", type=Path, default=RESULTS, help="LLM and judge output dir")
    args = parser.parse_args()
    results = args.results
    ref = load_reference(args.summary)

    print("== Table I reference N/Neu/P")
    for campaign, dist in ref.items():
        print(f"  {campaign}: {'/'.join(f'{x:.3f}' for x in dist)}")

    print("== Table II (Exp. 1-3): mean JSD over 50 campaign-seed runs")
    groups = defaultdict(list)
    for r in read_jsonl(results / "llm_exp123_metrics.jsonl"):
        groups[(r["experiment"], r["condition"], r["model"].split("/")[0])].append(jsd(r, ref))
    for key in sorted(groups):
        print(f"  {key}: {mean(groups[key]):.4f}")

    print("== Tables III/IV (Exp. 4-5): mean JSD")
    groups = defaultdict(list)
    for r in read_jsonl(results / "llm_exp45_metrics.jsonl"):
        groups[(r["experiment"], r["model"].split("/")[0], r["variant"], r["feed"], r["network"])].append(jsd(r, ref))
    for key in sorted(groups):
        print(f"  {key}: {mean(groups[key]):.4f}")

    print("== Judge: judge-labeled sentiment JSD (real / synthetic)")
    pairs = read_jsonl(results / "llm_judge_exp45_pairs.jsonl") if (results / "llm_judge_exp45_pairs.jsonl").exists() else []

    def judge_jsd(rows: list[dict], source: str) -> float:
        dist = [mean(r[f"{source}_{s}_weight"] for r in rows) for s in ORDER]
        # Pairs are drawn per campaign; weight the reference by each campaign's pair count.
        counts = defaultdict(int)
        for r in rows:
            counts[r["campaign"]] += 1
        target = [sum(ref[c][i] * n for c, n in counts.items()) / len(rows) for i in range(3)]
        return js_distance(dist, target)

    if pairs:
        print(f"  global: real={judge_jsd(pairs, 'real'):.3f} synthetic={judge_jsd(pairs, 'synthetic'):.3f}")
    by_campaign = defaultdict(list)
    for r in pairs:
        by_campaign[r["campaign"]].append(r)
    for campaign, rows in sorted(by_campaign.items()):
        print(f"  {campaign}: real={judge_jsd(rows, 'real'):.3f} synthetic={judge_jsd(rows, 'synthetic'):.3f}")

    if args.sweep:
        print("== Table V (non-generative sweep, N=500): rerun values")
        groups = defaultdict(list)
        for r in read_jsonl(args.sweep / "exp4_runs.jsonl"):
            if r["population"] == 500:
                groups[(r["feed"], r["network"])].append(r)
        for key, rows in sorted(groups.items()):
            print(f"  {key}: action={mean(r['action_rate'] for r in rows):.3f} reach={mean(r['reach_rate'] for r in rows):.3f} "
                  f"N/Neu/P={'/'.join(f'{mean(r[s + '_share'] for r in rows):.3f}' for s in ORDER)} "
                  f"JSD={mean(r['js_distance_to_calibration_target'] for r in rows):.3f} "
                  f"polar={mean(r['polarization_index'] for r in rows):.3f} cascade={mean(r['largest_cascade_share'] for r in rows):.3f}")


if __name__ == "__main__":
    main()
