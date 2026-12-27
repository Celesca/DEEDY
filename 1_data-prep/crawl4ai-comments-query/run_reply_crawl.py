"""Crawl reply structure for the paper's posts, one output file per campaign.

Reads posts/<platform>_posts_by_campaign.tsv (campaign, post URL, comment count)
and calls facebook_comments.py or tiktok_comments.py for each post. Outputs go
to ../data/<platform>/replies/<platform>_<campaign-slug>.jsonl, ready for
archive/MiroFish_App/experiments/reply_tree_check.py. The paper's own crawl is archived in
archive/1_data-prep/crawl4ai-comments-query/output/replies/ and is never written to.

Usage:
  python run_reply_crawl.py tiktok
  python run_reply_crawl.py facebook --profile ~/.crawl4ai/profiles/facebook-deedy
  python run_reply_crawl.py facebook --profile ... --dry-run   # print commands only

With --topics, posts come from a JSON file of {"topic", "ref": [urls]} entries
instead, and outputs go to ../data/<platform>/:
  python run_reply_crawl.py facebook --profile ... --topics ../topics/topics.json
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from paths import DATA  # noqa: E402

HERE = Path(__file__).resolve().parent
SLUGS = {"วิ่งแลกแว่น | Top Charoen": "top-charoen", "ไทยช่วยไทยพลัส": "thai-chuai-thai-plus"}


def slug(campaign: str) -> str:
    return SLUGS.get(campaign) or re.sub(r"[^a-z0-9]+", "-", campaign.lower()).strip("-")


def topic_rows(path: Path, platform: str) -> list[tuple[str, str]]:
    """(topic, url) pairs for one platform; other platforms' links are reported."""
    rows, skipped = [], []
    for item in json.loads(path.read_text(encoding="utf-8-sig")):
        for url in item["ref"]:
            host = (urlsplit(url).hostname or "").removeprefix("www.")
            (rows if host.endswith(f"{platform}.com") else skipped).append((item["topic"], url))
    for topic, url in skipped:
        print(f"not a {platform} link, skipped: {topic}: {url}")
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("platform", choices=["facebook", "tiktok"])
    parser.add_argument("--profile", help="logged-in browser profile (required for facebook)")
    parser.add_argument("--max-comments", type=int, default=2000)
    parser.add_argument("--campaign", action="append", default=[],
                        help="only crawl this campaign slug (repeatable), e.g. mk-buffet")
    parser.add_argument("--topics", type=Path, help="JSON file of topics and post URLs to crawl")
    parser.add_argument("--limit", type=int, help="only crawl the first N posts")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if args.platform == "facebook" and not args.profile:
        parser.error("--profile is required for facebook")

    if args.topics:
        out_dir = DATA / args.platform
        rows = topic_rows(args.topics, args.platform)
    else:
        out_dir = DATA / args.platform / "replies"
        rows = [tuple(line.split("\t")[:2]) for line in (HERE / "posts" / f"{args.platform}_posts_by_campaign.tsv")
                .read_text(encoding="utf-8").splitlines() if line.strip()]
    out_dir.mkdir(parents=True, exist_ok=True)
    slugs = {row[0]: slug(row[0]) for row in rows}
    if "" in slugs.values() or len(set(slugs.values())) < len(slugs):
        parser.error(f"topics need distinct file names; add them to SLUGS: {slugs}")
    if args.campaign:
        rows = [row for row in rows if slug(row[0]) in args.campaign]
        if not rows:
            parser.error(f"no posts for {args.campaign}; slugs: {', '.join(slugs.values())}")
    rows = rows[:args.limit]
    failures = 0
    for index, (campaign, url) in enumerate(rows, 1):
        output = out_dir / f"{args.platform}_{slug(campaign)}.jsonl"
        if args.platform == "tiktok":
            command = [sys.executable, str(HERE / "tiktok_comments.py"), "--post-url", url,
                       "--output", str(output), "--max-comments", str(args.max_comments)]
        else:
            command = [sys.executable, str(HERE / "facebook_comments.py"), "post", "--post-url", url,
                       "--profile", args.profile, "--output", str(output),
                       "--max-comments", str(args.max_comments),
                       "--scroll-rounds", "150", "--click-rounds", "150"]
        print(f"[{index}/{len(rows)}] {campaign}: {url}", flush=True)
        if args.dry_run:
            print("   ", " ".join(command))
            continue
        if subprocess.run(command).returncode != 0:
            failures += 1
            print(f"    failed; rerun later (outputs append, duplicates are skipped by id)")
    print(f"done; {failures} failed. Outputs in {out_dir}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
