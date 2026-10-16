"""Cluster-robust CIs for the blinded-judge headline metrics (no API calls).

run_llm_judge_exp45.py bootstraps pairs as if independent. Pairs from the same
campaign share campaign facts and a real-comment pool, and pairs from the same
campaign-seed share a simulated world, so this script re-reads
llm_judge_exp45_pairs.jsonl and reports pair-level, campaign-seed-cluster, and
campaign-cluster percentile bootstrap CIs.

Usage: python judge_cluster_ci.py --results ../result
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

import numpy as np

METRICS = (
    "simulated_realism_score",
    "gap_thai_naturalness",
    "gap_campaign_relevance",
    "gap_social_media_plausibility",
    "gap_pragmatic_cultural_fit",
    "gap_contextual_specificity",
    "gap_unsupported_claim_risk",
)
UNITS = {
    "pair": lambda r: r["pair_id"],
    "campaign_seed": lambda r: (r["campaign"], r["seed"]),
    "campaign": lambda r: r["campaign"],
}


def cluster_boot(clusters: list[np.ndarray], rng, n_boot: int) -> np.ndarray:
    means = np.empty(n_boot)
    for i in range(n_boot):
        picks = rng.integers(0, len(clusters), len(clusters))
        means[i] = np.concatenate([clusters[j] for j in picks]).mean()
    return means


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--results", type=Path, default=Path(__file__).parents[1] / "result")
    parser.add_argument("--n-boot", type=int, default=10000)
    parser.add_argument("--seed", type=int, default=20261017)
    args = parser.parse_args()

    rows = [json.loads(l) for l in (args.results / "llm_judge_exp45_pairs.jsonl").open(encoding="utf-8")]
    rng = np.random.default_rng(args.seed)
    out = []
    for metric in METRICS:
        record = {"metric": metric, "mean": float(np.mean([r[metric] for r in rows]))}
        for unit, key in UNITS.items():
            groups = defaultdict(list)
            for r in rows:
                groups[key(r)].append(float(r[metric]))
            means = cluster_boot([np.asarray(v) for v in groups.values()], rng, args.n_boot)
            record[f"{unit}_n"] = len(groups)
            record[f"{unit}_ci_lo"] = float(np.percentile(means, 2.5))
            record[f"{unit}_ci_hi"] = float(np.percentile(means, 97.5))
        out.append(record)
        print(f"{metric:32} mean={record['mean']:+.3f} "
              + " ".join(f"{u}[n={record[f'{u}_n']}]=[{record[f'{u}_ci_lo']:+.3f},{record[f'{u}_ci_hi']:+.3f}]"
                         for u in UNITS))

    path = args.results / "judge_cluster_ci.csv"
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0]))
        w.writeheader()
        w.writerows(out)
    print(f"wrote {path}")


if __name__ == "__main__":
    main()
