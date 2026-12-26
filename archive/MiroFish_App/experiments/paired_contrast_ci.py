"""Recompute Table VI paired sentiment-JSD contrasts with uncertainty of the mean.

This script separates empirical variation across matched units from
uncertainty in mean effects. For each contrast this reports:

- unit_p2.5 / unit_p97.5: spread of matched campaign-seed differences (the
  interval originally printed in Table VI);
- strat_ci: bootstrap CI of the mean, resampling seeds within each campaign
  (inference conditional on the five campaigns);
- cluster_ci: two-stage bootstrap CI of the mean, resampling campaigns and then
  seeds within them (generalizing to campaigns like these; wide with n=5).

With --summary, sentiment JSD is recomputed from each run's stored sentiment
shares against that file's reference ratios (for example the full-corpus labels
from archive/1_data-prep/apify/label_all_comments.py), so no API calls are needed.

Usage (from MiroFish_App/): python -m experiments.paired_contrast_ci [--summary path.csv] [--out path.csv]
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

import numpy as np

from archive.MiroFish_App.experiments.run_paper_pilot import js_distance

DEEPSEEK = "deepseek/deepseek-v4-flash-0731"
QWEN = "qwen"  # any Qwen comparator: qwen3-8b (31-8-2026 version) or qwen3.5-flash (current)
NONE = "none"

# (experiment label, comparison, contrast, experiment key, first arm, second arm)
# An arm is (condition, model) or a list of such pairs to pool over generators.
CONTRASTS = [
    ("Exp. 1", "DeepSeek", "Grounded - ungrounded", "exp1_grounding",
     [("seed_only", DEEPSEEK)], [("ungrounded", DEEPSEEK)]),
    ("Exp. 1", "Qwen", "Grounded - ungrounded", "exp1_grounding",
     [("seed_only", QWEN)], [("ungrounded", QWEN)]),
    ("Exp. 2", "DeepSeek", "Thai-context - translated", "exp2_thai_adaptation",
     [("thai_context_prompt", DEEPSEEK)], [("translated_unadapted", DEEPSEEK)]),
    ("Exp. 2", "Qwen", "Thai-context - translated", "exp2_thai_adaptation",
     [("thai_context_prompt", QWEN)], [("translated_unadapted", QWEN)]),
    ("Exp. 3", "Cross-model", "DeepSeek - Qwen", "exp3_core_model",
     [("deepseek_v4_flash", DEEPSEEK)], [("comparison_model", QWEN)]),
    ("Exp. 3", "Cross-tier", "DeepSeek - stochastic ABM", "exp3_core_model",
     [("deepseek_v4_flash", DEEPSEEK)], [("non_generative_uniform_abm", NONE)]),
    ("Exp. 3", "Cross-tier", "Qwen - stochastic ABM", "exp3_core_model",
     [("comparison_model", QWEN)], [("non_generative_uniform_abm", NONE)]),
    ("Exp. 5", "Pooled generators", "Clarity - baseline", "exp5_application",
     [("clarity_frame", DEEPSEEK), ("clarity_frame", QWEN)],
     [("baseline", DEEPSEEK), ("baseline", QWEN)]),
]


def load_targets(summary: Path) -> dict[str, tuple[float, float, float]]:
    with summary.open(encoding="utf-8-sig", newline="") as handle:
        return {
            row["Topic"].strip(): tuple(float(row[f"{s}_Ratio"]) for s in ("Negative", "Neutral", "Positive"))
            for row in csv.DictReader(handle)
        }


def load_jsd(results: Path, targets: dict | None = None) -> dict:
    jsd = {}
    for name in ("llm_exp123_metrics.jsonl", "llm_exp45_metrics.jsonl"):
        for line in (results / name).open(encoding="utf-8"):
            r = json.loads(line)
            cond = r.get("condition") or r.get("variant")
            cond = "comparison_model" if cond == "qwen3_8b" else cond
            model = QWEN if r["model"].startswith("qwen/") else r["model"]
            key = (r["experiment"], cond, model, r["campaign"], r["seed"])
            if targets is None:
                jsd[key] = r["sentiment_js_distance"]
            else:
                shares = [r[f"{s}_share"] for s in ("negative", "neutral", "positive")]
                jsd[key] = js_distance(shares, targets[r["campaign"]]) if sum(shares) > 0 else None
    return jsd


def unit_diffs(jsd, exp, first, second) -> dict[str, list[float]]:
    """Matched differences grouped by campaign; pooled arms pair by generator."""
    by_campaign = defaultdict(list)
    campaigns_seeds = {(k[3], k[4]) for k in jsd if k[0] == exp}
    for campaign, seed in sorted(campaigns_seeds):
        for (c1, m1), (c2, m2) in zip(first, second):
            a = jsd.get((exp, c1, m1, campaign, seed))
            b = jsd.get((exp, c2, m2, campaign, seed))
            if a is not None and b is not None:  # None also marks runs with no sentiment output
                by_campaign[campaign].append(a - b)
    return dict(by_campaign)


def stratified_boot(groups, rng, n_boot):
    arrays = [np.asarray(v) for v in groups.values()]
    weights = np.array([len(a) for a in arrays], dtype=float)
    means = np.empty(n_boot)
    for i in range(n_boot):
        m = [rng.choice(a, len(a)).mean() for a in arrays]
        means[i] = np.average(m, weights=weights)
    return means


def cluster_boot(groups, rng, n_boot):
    arrays = [np.asarray(v) for v in groups.values()]
    means = np.empty(n_boot)
    for i in range(n_boot):
        picks = rng.integers(0, len(arrays), len(arrays))
        means[i] = np.concatenate([rng.choice(arrays[j], len(arrays[j])) for j in picks]).mean()
    return means


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--results", type=Path, default=Path(__file__).parents[1] / "result")
    parser.add_argument("--out", type=Path, default=None)
    parser.add_argument("--n-boot", type=int, default=10000)
    parser.add_argument("--seed", type=int, default=20261017)
    parser.add_argument("--summary", type=Path, default=None)
    args = parser.parse_args()
    out = args.out or args.results / "paired_contrast_ci.csv"

    jsd = load_jsd(args.results, load_targets(args.summary) if args.summary else None)
    rng = np.random.default_rng(args.seed)
    rows = []
    for label, comparison, contrast, exp, first, second in CONTRASTS:
        groups = unit_diffs(jsd, exp, first, second)
        d = np.concatenate([np.asarray(v) for v in groups.values()])
        strat = stratified_boot(groups, rng, args.n_boot)
        clus = cluster_boot(groups, rng, args.n_boot)
        rows.append({
            "experiment": label, "comparison": comparison, "contrast": contrast,
            "n_units": len(d), "n_campaigns": len(groups),
            "mean": d.mean(), "sd": d.std(ddof=1),
            "unit_p2.5": np.percentile(d, 2.5), "unit_p97.5": np.percentile(d, 97.5),
            "strat_ci_lo": np.percentile(strat, 2.5), "strat_ci_hi": np.percentile(strat, 97.5),
            "cluster_ci_lo": np.percentile(clus, 2.5), "cluster_ci_hi": np.percentile(clus, 97.5),
            "share_units_favoring_first": float((d < 0).mean()),
        })

    with out.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    for r in rows:
        print(f"{r['experiment']:7} {r['comparison']:18} {r['contrast']:28} n={r['n_units']:3} "
              f"mean={r['mean']:+.4f} unit=[{r['unit_p2.5']:+.3f},{r['unit_p97.5']:+.3f}] "
              f"strat=[{r['strat_ci_lo']:+.4f},{r['strat_ci_hi']:+.4f}] "
              f"cluster=[{r['cluster_ci_lo']:+.4f},{r['cluster_ci_hi']:+.4f}]")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
