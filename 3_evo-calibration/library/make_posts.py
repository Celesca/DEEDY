#!/usr/bin/env python3
"""Collect the campaign posts people actually saw before commenting.

These are stimuli (scenario facts S), not reactions: Facebook `post_text` from
the reply crawl, and TikTok captions (tiktok_captions.json, read from each
video page's `desc` field on 2026-12-10, since oEmbed returns none). Comment
text is never read here. Writes posts.json: {campaign: [{platform, author,
url, text}, ...]}.
"""

from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).parent
REPLIES = HERE.parents[1] / "1_data-prep" / "crawl4ai-comments-query" / "output" / "replies"
CAMPAIGNS = {
    "kfc-bucket-ware": "KFC Bucket Ware",
    "mk-buffet": "MK Buffet",
    "parameter-gelato": "Parameter Gelato",
    "top-charoen": "วิ่งแลกแว่น | Top Charoen",
    "thai-chuai-thai-plus": "ไทยช่วยไทยพลัส",
}
MAX_CHARS = 1200


def main() -> None:
    posts: dict[str, list[dict]] = {name: [] for name in CAMPAIGNS.values()}
    for path in sorted(REPLIES.glob("facebook_*.jsonl")):
        campaign = CAMPAIGNS[path.stem.removeprefix("facebook_")]
        seen = set()
        for line in path.open(encoding="utf-8"):
            row = json.loads(line)
            url, text = row["post_url"], (row.get("post_text") or "").strip()
            if url in seen or not text:
                continue
            seen.add(url)
            posts[campaign].append({"platform": "facebook", "author": "", "url": url,
                                    "text": text[:MAX_CHARS]})
    for url, item in json.loads((HERE / "tiktok_captions.json").read_text(encoding="utf-8")).items():
        if item["caption"].strip():
            posts[CAMPAIGNS[item["campaign"]]].append({
                "platform": "tiktok", "author": "@" + item["author"], "url": url,
                "text": item["caption"].strip()[:MAX_CHARS],
            })
    (HERE / "posts.json").write_text(json.dumps(posts, ensure_ascii=False, indent=1), encoding="utf-8")
    for campaign, items in posts.items():
        print(f"{campaign}: {len(items)} posts")


if __name__ == "__main__":
    main()
