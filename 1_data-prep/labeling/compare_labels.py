#!/usr/bin/env python3
"""Compare two comment-sentiment label files, comment by comment and per campaign.

Reports Cohen's kappa and raw agreement on comments both files label, the
confusion matrix, and each campaign's sentiment shares with the
Jensen-Shannon distance between them (the f1 metric, base-2, square-rooted).

  python compare_labels.py ../../archive/1_data-prep/apify/data/comment_sentiment_labels.jsonl \
      ../../archive/1_data-prep/apify/data/comment_sentiment_labels_<tag>.jsonl
"""

from __future__ import annotations

import argparse
import json
import math
from collections import Counter, defaultdict
from pathlib import Path

SENTIMENTS = ("positive", "neutral", "negative")


def load(path: Path, model: str | None) -> dict[str, tuple[str, str]]:
    """{comment key: (topic, sentiment)} from one model's rows (a file may hold several)."""
    out = {}
    for line in path.open(encoding="utf-8"):
        row = json.loads(line)
        if model is None or row.get("model") == model:
            out[row["key"]] = (row["topic"], row["sentiment"])
    return out


def kappa(pairs: list[tuple[str, str]]) -> tuple[float, float]:
    n = len(pairs)
    observed = sum(a == b for a, b in pairs) / n
    left, right = Counter(a for a, _ in pairs), Counter(b for _, b in pairs)
    expected = sum(left[s] * right[s] for s in SENTIMENTS) / n ** 2
    return (observed - expected) / (1 - expected), observed


def js_distance(p: list[float], q: list[float]) -> float:
    m = [(a + b) / 2 for a, b in zip(p, q)]

    def kl(x, y):
        return sum(a * math.log2(a / b) for a, b in zip(x, y) if a > 0)

    return math.sqrt(max(0.0, (kl(p, m) + kl(q, m)) / 2))


def shares(labels: list[str]) -> list[float]:
    counts = Counter(labels)
    return [counts[s] / len(labels) for s in SENTIMENTS]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("reference", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--reference-model", default="openai/gpt-6-luna-decisions",
                        help="the model whose labels built campaign_sentiment_summary_full.csv")
    parser.add_argument("--candidate-model")
    args = parser.parse_args()
    ref = load(args.reference, args.reference_model)
    cand = load(args.candidate, args.candidate_model)
    common = sorted(set(ref) & set(cand))
    print(f"reference {len(ref)}, candidate {len(cand)}, both {len(common)}")

    k, agree = kappa([(ref[c][1], cand[c][1]) for c in common])
    print(f"overall: kappa={k:.3f} agreement={agree:.3f}")
    confusion = Counter((ref[c][1], cand[c][1]) for c in common)
    print("confusion (rows reference, columns candidate):")
    print("            " + " ".join(f"{s:>9}" for s in SENTIMENTS))
    for a in SENTIMENTS:
        print(f"  {a:9} " + " ".join(f"{confusion[(a, b)]:9d}" for b in SENTIMENTS))

    by_topic: dict[str, list[str]] = defaultdict(list)
    for c in common:
        by_topic[ref[c][0]].append(c)
    print("\ncampaign                  n   kappa   reference (pos/neu/neg)   candidate (pos/neu/neg)   JSD")
    for topic, keys in sorted(by_topic.items()):
        tk, _ = kappa([(ref[c][1], cand[c][1]) for c in keys])
        r, s = shares([ref[c][1] for c in keys]), shares([cand[c][1] for c in keys])
        fmt = lambda v: "/".join(f"{x:.2f}" for x in v)  # noqa: E731
        print(f"{topic[:24]:24} {len(keys):4d}  {tk:6.3f}   {fmt(r):>22}   {fmt(s):>22}   {js_distance(r, s):.3f}")


if __name__ == "__main__":
    main()
