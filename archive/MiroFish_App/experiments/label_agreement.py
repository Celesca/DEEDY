"""Per-comment agreement between the reference labeler and the blinded judge (no API calls).

The judge (GLM-5.3-Flash) labeled the sentiment of each sampled authentic
comment in both presentation orders. Pairs where the two orders disagree are
skipped; the rest are matched to the reference labels (GPT-6 Luna Decisions)
by text hash and compared with raw agreement and Cohen's kappa.

Usage (from MiroFish_App/): python -m experiments.label_agreement
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).parents[2]
LABELS = ROOT / "archive/1_data-prep/apify/data/comment_sentiment_labels.jsonl"
PAIRS = ROOT / "MiroFish_App/result_rerun/llm_judge_exp45_pairs.jsonl"
LABEL_MODEL = "openai/gpt-6-luna-decisions"
SENTIMENTS = ("negative", "neutral", "positive")


def main() -> None:
    reference = {}
    for line in LABELS.open(encoding="utf-8"):
        row = json.loads(line)
        if row["model"] == LABEL_MODEL:
            reference[row["text_sha256"]] = row["sentiment"]

    pairs = [json.loads(line) for line in PAIRS.open(encoding="utf-8")]
    matched = []
    for pair in pairs:
        weights = {s: pair[f"real_{s}_weight"] for s in SENTIMENTS}
        if max(weights.values()) < 1.0:  # the two presentation orders disagreed
            continue
        judge = max(weights, key=weights.get)
        if pair["real_comment_sha256"] in reference:
            matched.append((judge, reference[pair["real_comment_sha256"]]))

    n = len(matched)
    observed = sum(a == b for a, b in matched) / n
    judge_counts, ref_counts = Counter(a for a, _ in matched), Counter(b for _, b in matched)
    expected = sum(judge_counts[s] * ref_counts[s] for s in SENTIMENTS) / n**2
    kappa = (observed - expected) / (1 - expected)
    print(f"pairs={len(pairs)} order-consistent and matched={n} agreement={observed:.3f} kappa={kappa:.3f}")


if __name__ == "__main__":
    main()
