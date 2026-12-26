"""Seed reliability of campaign-level sentiment JSD (no API calls).

For each experiment arm, a one-way ICC(1) treats campaigns as groups and seeds
as repeated runs: ICC near 1 means campaign differences reproduce across seeds;
near 0 means seed noise dominates. With --summary, JSD is recomputed from the
stored sentiment shares against that reference.

Usage (from MiroFish_App/): python -m experiments.seed_reliability [--summary ref.csv] [--out path.csv]
"""

from __future__ import annotations

import argparse
import csv
import json
from collections import defaultdict
from pathlib import Path

import numpy as np

RESULTS = Path(__file__).parents[1] / "result"


def icc1(groups: list[np.ndarray]) -> tuple[float, float, float]:
    n = min(len(g) for g in groups)
    groups = [g[:n] for g in groups]
    means = np.array([g.mean() for g in groups])
    msb = n * means.var(ddof=1)
    msw = float(np.mean([g.var(ddof=1) for g in groups]))
    return (msb - msw) / (msb + (n - 1) * msw), float(np.sqrt(msw)), float(means.std(ddof=1))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--summary", type=Path)
    parser.add_argument("--out", type=Path, default=RESULTS / "seed_reliability.csv")
    parser.add_argument("--results", type=Path, default=RESULTS)
    args = parser.parse_args()
    ref = None
    if args.summary:
        from archive.MiroFish_App.experiments.rescore_reference import jsd, load_reference

        ref = load_reference(args.summary)
    arms: dict[tuple, dict[str, list[float]]] = defaultdict(lambda: defaultdict(list))
    for name in ("llm_exp123_metrics.jsonl", "llm_exp45_metrics.jsonl"):
        for line in (args.results / name).open(encoding="utf-8"):
            r = json.loads(line)
            value = jsd(r, ref) if ref else r.get("sentiment_js_distance")
            if value is None:
                continue
            key = (r["experiment"], r.get("condition") or r.get("variant"), r["model"],
                   r.get("feed") or "", r.get("network") or "")
            arms[key][r["campaign"]].append(value)

    rows = []
    for key, by_campaign in sorted(arms.items()):
        icc, within, between = icc1([np.asarray(v) for v in by_campaign.values()])
        rows.append(dict(zip(("experiment", "condition", "model", "feed", "network"), key),
                         icc1=round(icc, 3), within_seed_sd=round(within, 4), between_campaign_sd=round(between, 4)))
        print(f"{' / '.join(k for k in key if k):95} ICC={icc:+.2f} within={within:.3f} between={between:.3f}")

    out = args.out
    with out.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
