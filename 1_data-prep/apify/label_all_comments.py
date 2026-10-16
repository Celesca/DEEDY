"""Label the sentiment of every crawled comment through OpenRouter.

llm_prelabel.py labels only the first 80 comments per campaign and rescales the
counts to the full topic size. This script labels all comments individually so
the reference distribution used for sentiment JSD rests on the whole corpus.

Outputs (resumable; rerun to fill gaps):
- data/comment_sentiment_labels.jsonl  one row per comment (no author or text)
- data/campaign_sentiment_summary_full.csv  same columns as
  campaign_sentiment_summary.csv, usable as --summary for the experiment runners

Usage:
  OPENROUTER_API_KEY=... python label_all_comments.py            # label + summarize
  python label_all_comments.py --summarize-only                   # no API calls
  python label_all_comments.py --dry-run                          # print plan only
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from threading import Lock

DATA = Path(__file__).parent / "data"
SENTIMENTS = ("positive", "neutral", "negative")
DEFAULT_MODEL = "deepseek/deepseek-v4-flash-0731"
PROMPT_VERSION = "deedy-comment-sentiment-v1"
URL_RE = re.compile(r"(?i)\b(?:https?://|www\.)\S+")
MENTION_RE = re.compile(r"(?<!\w)@[A-Za-z0-9_.-]+")

SYSTEM = """You label the sentiment of Thai social-media comments about a marketing campaign.
For each comment, decide the commenter's attitude toward the campaign, brand, or product:
- positive: praise, desire to buy, enjoyment, support
- negative: complaint, criticism, mockery, distrust, anger
- neutral: questions, tagging friends, information, off-topic, or no clear attitude
Read sarcasm and Thai slang by intent, not surface words. Emoji-only comments count by their evident tone.
Return one JSON object {"labels": [{"id": <id>, "sentiment": "positive|neutral|negative"}, ...]} covering every id, and nothing else."""


def sha256(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def clean(text: str) -> str:
    text = MENTION_RE.sub("@user", URL_RE.sub("[URL]", text))
    return " ".join(text.split())[:500]


def load_comments(path: Path) -> list[dict]:
    rows = []
    for line in path.open(encoding="utf-8"):
        thread = json.loads(line)
        for index, comment in enumerate(thread.get("comments") or []):
            text = str(comment.get("text") or "").strip()
            locator = "\x1f".join((thread["topic"], thread.get("post_url") or "", str(comment.get("comment_id") or index)))
            rows.append({
                "key": sha256(locator)[:24],
                "topic": thread["topic"],
                "platform": thread.get("platform"),
                "text_sha256": sha256(text),
                "text": clean(text),
            })
    return rows


def call_openrouter(batch: list[dict], *, key: str, base_url: str, model: str, retries: int = 4) -> dict[str, str]:
    numbered = {str(i): row for i, row in enumerate(batch)}
    user = f"Campaign: {batch[0]['topic']}\n\n" + "\n".join(
        f"[{i}] {row['text'] or '(empty)'}" for i, row in numbered.items()
    )
    payload = {
        "model": model,
        "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}],
        "temperature": 0,
        "seed": int(sha256(batch[0]["key"])[:8], 16),
        "response_format": {"type": "json_object"},
        "reasoning": {"enabled": False},
    }
    request = urllib.request.Request(
        base_url.rstrip("/") + "/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
            "X-Title": os.environ.get("OPENROUTER_APP_TITLE", "DEEDY Thai Campaign Simulation"),
        },
    )
    for attempt in range(1, retries + 1):
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                body = json.loads(response.read())
            content = body["choices"][0]["message"]["content"]
            labels = json.loads(content[content.index("{"): content.rindex("}") + 1])["labels"]
            out = {}
            for item in labels:
                sentiment = str(item.get("sentiment", "")).lower()
                row = numbered.get(str(item.get("id")))
                if row and sentiment in SENTIMENTS:
                    out[row["key"]] = sentiment
            if len(out) == len(batch):
                return out
            raise ValueError(f"labeled {len(out)}/{len(batch)}")
        except (urllib.error.URLError, ValueError, KeyError, json.JSONDecodeError) as error:
            if attempt == retries:
                print(f"batch {batch[0]['key']} failed: {error}", file=sys.stderr)
                return {}
            time.sleep(2 ** attempt)
    return {}


def summarize(comments: list[dict], labels: dict[str, str], out: Path) -> None:
    by_topic: dict[str, Counter] = defaultdict(Counter)
    totals = Counter(row["topic"] for row in comments)
    for row in comments:
        if row["key"] in labels:
            by_topic[row["topic"]][labels[row["key"]]] += 1
    with out.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["Topic", "Total_Comments", "Positive_Comments", "Neutral_Comments", "Negative_Comments",
                    "Positive_Ratio", "Neutral_Ratio", "Negative_Ratio", "Labeled_Comments"])
        for topic in sorted(totals):
            c = by_topic[topic]
            n = sum(c.values()) or 1
            w.writerow([topic, totals[topic], c["positive"], c["neutral"], c["negative"],
                        round(c["positive"] / n, 4), round(c["neutral"] / n, 4), round(c["negative"] / n, 4),
                        sum(c.values())])
            print(f"{topic}: labeled {sum(c.values())}/{totals[topic]} "
                  f"pos={c['positive'] / n:.3f} neu={c['neutral'] / n:.3f} neg={c['negative'] / n:.3f}")
    print(f"wrote {out}")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=DATA / "social_comments_crawled.jsonl")
    parser.add_argument("--labels", type=Path, default=DATA / "comment_sentiment_labels.jsonl")
    parser.add_argument("--summary", type=Path, default=DATA / "campaign_sentiment_summary_full.csv")
    parser.add_argument("--model", default=os.environ.get("LABEL_MODEL_NAME", DEFAULT_MODEL))
    parser.add_argument("--batch-size", type=int, default=25)
    parser.add_argument("--concurrency", type=int, default=6)
    parser.add_argument("--summarize-only", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    comments = load_comments(args.input)
    labels: dict[str, str] = {}
    if args.labels.exists():
        for line in args.labels.open(encoding="utf-8"):
            row = json.loads(line)
            if row.get("model") == args.model and row.get("prompt_version") == PROMPT_VERSION:
                labels[row["key"]] = row["sentiment"]
    pending = [row for row in comments if row["key"] not in labels]
    batches: list[list[dict]] = []
    for topic in sorted({row["topic"] for row in pending}):
        rows = [row for row in pending if row["topic"] == topic]
        batches += [rows[i:i + args.batch_size] for i in range(0, len(rows), args.batch_size)]
    print(f"comments={len(comments)} labeled={len(labels)} pending={len(pending)} batches={len(batches)} model={args.model}")

    if args.dry_run:
        return
    if pending and not args.summarize_only:
        key = os.environ.get("OPENROUTER_API_KEY") or os.environ.get("LLM_API_KEY")
        if not key:
            sys.exit("OPENROUTER_API_KEY is required (or use --summarize-only)")
        base_url = os.environ.get("LLM_BASE_URL", "https://openrouter.ai/api/v1")
        lock = Lock()
        with ThreadPoolExecutor(max_workers=args.concurrency) as pool, args.labels.open("a", encoding="utf-8") as sink:
            futures = [pool.submit(call_openrouter, b, key=key, base_url=base_url, model=args.model) for b in batches]
            by_key = {row["key"]: row for row in pending}
            for done, future in enumerate(as_completed(futures), 1):
                result = future.result()
                with lock:
                    for comment_key, sentiment in result.items():
                        row = by_key[comment_key]
                        sink.write(json.dumps({
                            "key": comment_key, "topic": row["topic"], "platform": row["platform"],
                            "text_sha256": row["text_sha256"], "sentiment": sentiment,
                            "model": args.model, "prompt_version": PROMPT_VERSION,
                        }, ensure_ascii=False) + "\n")
                        labels[comment_key] = sentiment
                    sink.flush()
                if done % 20 == 0:
                    print(f"{done}/{len(batches)} batches")
    summarize(comments, labels, args.summary)


if __name__ == "__main__":
    main()
