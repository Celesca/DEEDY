"""Export a stratified sample of Bluesky posts for one human to label blind.

Draws the same number of posts from every topic (only posts the labeler would send
to the model, so no empty posts), shuffles them across topics, and writes a CSV with
the text, the reply/quote context and the topic's sentiment target. No author, no
model label. Fill the "human_label" column with positive, neutral, negative or
irrelevant, using the definitions in docs/labeling.md.

Output (gitignored, holds post text): data/bluesky/labels/human_sample.csv

Usage:
  python export_human_sample.py                 # 10 per topic, seed 2027
  python export_human_sample.py --per-topic 40 --seed 2028 --exclude human_sample.csv --out human_sample_2.csv
  python export_human_sample.py --source x --per-topic 5   # X: data/x/labels/human_sample.csv
"""

from __future__ import annotations

import argparse
import csv
import json
import random
from collections import defaultdict
from pathlib import Path

from label_all_comments import BLUESKY, TOPICS, X, load_bluesky, load_x


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--per-topic", type=int, default=10)
    parser.add_argument("--seed", type=int, default=2027)
    parser.add_argument("--out", default=str(BLUESKY / "labels" / "human_sample.csv"))
    parser.add_argument("--exclude", nargs="*", type=Path, default=[], help="earlier sample CSVs whose posts must not be drawn again")
    parser.add_argument("--source", choices=["bluesky", "x"], default="bluesky",
                        help="x: the label pool of x/clean_replies.py; label_tool's 'irrelevant' stands for not_related")
    args = parser.parse_args()

    if args.source == "x":
        topics_path = TOPICS / "topics.json"
        target_of = {t["topic"]: t.get("sentiment_target") or t["topic"]
                     for t in json.loads(topics_path.read_text(encoding="utf-8"))}
        if args.out == parser.get_default("out"):
            args.out = str(X / "labels" / "human_sample.csv")
    else:
        topics_path = TOPICS / "bluesky.json"
        target_of = {t["slug"]: t["sentiment_target"] for t in json.loads(topics_path.read_text(encoding="utf-8"))}
    used = set()
    for path in args.exclude:
        with path.open(encoding="utf-8-sig", newline="") as f:
            used |= {r["key"] for r in csv.DictReader(f)}
    by_topic = defaultdict(list)
    pool = load_x(X / "clean" / "replies.jsonl", topics_path, []) if args.source == "x" else load_bluesky(BLUESKY, topics_path, [])
    for row in pool:
        if row["key"] not in used:
            by_topic[row["topic"]].append(row)

    rng = random.Random(args.seed)
    sample = []
    for topic in sorted(by_topic):
        rows = sorted(by_topic[topic], key=lambda r: r["key"])
        sample += rng.sample(rows, min(args.per_topic, len(rows)))
    rng.shuffle(sample)

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    if out.exists():
        raise SystemExit(f"{out} exists; delete it first so a filled-in sample is never overwritten")
    with out.open("w", encoding="utf-8-sig", newline="") as f:  # utf-8-sig so Excel reads it
        writer = csv.writer(f)
        writer.writerow(["n", "key", "topic", "sentiment_target", "text", "replying_to", "quoting", "human_label", "note"])
        for n, row in enumerate(sample, 1):
            writer.writerow([n, row["key"], row["topic"], target_of[row["topic"]], row["text"],
                             row["context"], row.get("quoting", ""), "", ""])
    print(f"wrote {len(sample)} posts from {len(by_topic)} topics to {out}")


if __name__ == "__main__":
    main()
