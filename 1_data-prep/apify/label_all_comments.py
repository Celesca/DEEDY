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
DEFAULT_MODEL = "openai/gpt-6-luna-decisions"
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


def load_root_env() -> None:
    """Read the repository-root .env without overriding variables already set."""
    path = Path(__file__).resolve().parents[2] / ".env"
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def sha256(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def clean(text: str) -> str:
    text = MENTION_RE.sub("@user", URL_RE.sub("[URL]", text))
    return " ".join(text.split())[:500]


def load_comments(path: Path) -> list[dict]:
    """One row per unique comment; the crawl repeats some comments verbatim (same id and text)."""
    rows, seen = [], set()
    for line in path.open(encoding="utf-8"):
        thread = json.loads(line)
        for index, comment in enumerate(thread.get("comments") or []):
            text = str(comment.get("text") or "").strip()
            locator = "\x1f".join((thread["topic"], thread.get("post_url") or "", str(comment.get("comment_id") or index)))
            key = sha256(locator)[:24]
            if key in seen:
                continue
            seen.add(key)
            rows.append({
                "key": key,
                "topic": thread["topic"],
                "platform": thread.get("platform"),
                "text_sha256": sha256(text),
                "text": clean(text),
            })
    return rows


CRITERIA = {
    "positive": "praise, desire to buy, enjoyment, support",
    "neutral": "question, tagging a friend, information, off-topic, or no clear attitude",
    "negative": "complaint, criticism, mockery, distrust, anger",
}


def post_json(url: str, payload: dict, key: str) -> dict:
    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
            "X-Title": os.environ.get("OPENROUTER_APP_TITLE", "DEEDY Thai Campaign Simulation"),
        },
    )
    with urllib.request.urlopen(request, timeout=120) as response:
        return json.loads(response.read())


def call_decisions(batch: list[dict], *, key: str, base_url: str, model: str, retries: int = 4) -> dict[str, dict]:
    """Decisions API: one choice question per comment; returns label plus probabilities."""
    numbered = {f"c{i}": row for i, row in enumerate(batch)}
    state = f"Campaign: {batch[0]['topic']}\n" + "\n".join(
        f"[{qid}] {row['text'] or '(empty)'}" for qid, row in numbered.items()
    )
    questions = {
        qid: {
            "type": "choice",
            "instructions": f"Sentiment of comment [{qid}] toward the campaign, brand, or product. "
                            "Judge sarcasm and Thai slang by intent; judge emoji-only comments by evident tone.",
            "criteria": CRITERIA,
        }
        for qid in numbered
    }
    url = base_url.rstrip("/").removesuffix("/v1") + "/alpha/decisions"
    for attempt in range(1, retries + 1):
        try:
            answers = post_json(url, {"model": model, "state": state, "questions": questions}, key)["answers"]
            out = {
                row["key"]: {"sentiment": answers[qid]["choice"], "probabilities": answers[qid]["probabilities"]}
                for qid, row in numbered.items()
                if answers.get(qid, {}).get("choice") in SENTIMENTS
            }
            if len(out) == len(batch):
                return out
            raise ValueError(f"labeled {len(out)}/{len(batch)}")
        except urllib.error.HTTPError as error:
            if 400 <= error.code < 500 and error.code != 429:
                raise RuntimeError(f"OpenRouter rejected the request ({error.code}): {error.read()[:300]!r}") from error
            if attempt == retries:
                print(f"batch {batch[0]['key']} failed: HTTP {error.code}", file=sys.stderr)
                return {}
            time.sleep(2 ** attempt)
        except (urllib.error.URLError, ValueError, KeyError, json.JSONDecodeError) as error:
            if attempt == retries:
                print(f"batch {batch[0]['key']} failed: {error}", file=sys.stderr)
                return {}
            time.sleep(2 ** attempt)
    return {}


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
        "max_tokens": 6000,
    }
    # Some models (e.g. GLM-5.3-Flash) reject disabled reasoning; others default it on.
    if os.environ.get("LABEL_DISABLE_REASONING", "").lower() in ("1", "true"):
        payload["reasoning"] = {"enabled": False}
    elif os.environ.get("LABEL_REASONING_EFFORT"):
        payload["reasoning"] = {"effort": os.environ["LABEL_REASONING_EFFORT"]}
    # Server-specific fields, e.g. '{"reasoning_effort": "low"}' for gpt-oss on vLLM.
    payload.update(json.loads(os.environ.get("LABEL_EXTRA_BODY") or "{}"))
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
            content = body["choices"][0]["message"].get("content")
            if not content:
                raise ValueError(f"empty content (finish_reason={body['choices'][0].get('finish_reason')})")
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
        except urllib.error.HTTPError as error:
            if 400 <= error.code < 500 and error.code != 429:
                raise RuntimeError(f"OpenRouter rejected the request ({error.code}): {error.read()[:300]!r}") from error
            if attempt == retries:
                print(f"batch {batch[0]['key']} failed: HTTP {error.code}", file=sys.stderr)
                return {}
            time.sleep(2 ** attempt)
        except (urllib.error.URLError, ValueError, KeyError, json.JSONDecodeError) as error:
            if attempt == retries:
                print(f"batch {batch[0]['key']} failed: {error}", file=sys.stderr)
                return {}
            time.sleep(2 ** attempt)
    return {}


def summarize(comments: list[dict], labels: dict[str, str], out: Path, probs: dict[str, dict] | None = None) -> None:
    """Hard ratios count argmax labels; Soft_* ratios average label probabilities when available."""
    probs = probs or {}
    by_topic: dict[str, Counter] = defaultdict(Counter)
    soft: dict[str, Counter] = defaultdict(Counter)
    totals = Counter(row["topic"] for row in comments)
    for row in comments:
        if row["key"] in labels:
            by_topic[row["topic"]][labels[row["key"]]] += 1
        for sentiment, prob in probs.get(row["key"], {}).items():
            soft[row["topic"]][sentiment] += prob
    with out.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["Topic", "Total_Comments", "Positive_Comments", "Neutral_Comments", "Negative_Comments",
                    "Positive_Ratio", "Neutral_Ratio", "Negative_Ratio", "Labeled_Comments",
                    "Soft_Positive_Ratio", "Soft_Neutral_Ratio", "Soft_Negative_Ratio"])
        for topic in sorted(totals):
            c = by_topic[topic]
            n = sum(c.values()) or 1
            w.writerow([topic, totals[topic], c["positive"], c["neutral"], c["negative"],
                        round(c["positive"] / n, 4), round(c["neutral"] / n, 4), round(c["negative"] / n, 4),
                        sum(c.values())]
                       + [round(soft[topic][s] / (sum(soft[topic].values()) or 1), 4) if soft[topic] else ""
                          for s in ("positive", "neutral", "negative")])
            print(f"{topic}: labeled {sum(c.values())}/{totals[topic]} "
                  f"pos={c['positive'] / n:.3f} neu={c['neutral'] / n:.3f} neg={c['negative'] / n:.3f}")
    print(f"wrote {out}")


def main() -> None:
    load_root_env()
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=DATA / "social_comments_crawled.jsonl")
    parser.add_argument("--labels", type=Path, default=DATA / "comment_sentiment_labels.jsonl")
    parser.add_argument("--summary", type=Path, default=DATA / "campaign_sentiment_summary_full.csv")
    parser.add_argument("--model", default=os.environ.get("LABEL_MODEL_NAME") or DEFAULT_MODEL)
    parser.add_argument("--batch-size", type=int, default=25)
    parser.add_argument("--concurrency", type=int, default=6)
    parser.add_argument("--summarize-only", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    comments = load_comments(args.input)
    labels: dict[str, str] = {}
    probs: dict[str, dict] = {}
    if args.labels.exists():
        for line in args.labels.open(encoding="utf-8"):
            row = json.loads(line)
            if row.get("model") == args.model and row.get("prompt_version") == PROMPT_VERSION:
                labels[row["key"]] = row["sentiment"]
                if row.get("probabilities"):
                    probs[row["key"]] = row["probabilities"]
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
            call = call_decisions if args.model.endswith("-decisions") else call_openrouter
            futures = [pool.submit(call, b, key=key, base_url=base_url, model=args.model) for b in batches]
            by_key = {row["key"]: row for row in pending}
            for done, future in enumerate(as_completed(futures), 1):
                result = future.result()
                with lock:
                    for comment_key, answer in result.items():
                        answer = answer if isinstance(answer, dict) else {"sentiment": answer}
                        row = by_key[comment_key]
                        sink.write(json.dumps({
                            "key": comment_key, "topic": row["topic"], "platform": row["platform"],
                            "text_sha256": row["text_sha256"], "sentiment": answer["sentiment"],
                            "probabilities": answer.get("probabilities"),
                            "model": args.model, "prompt_version": PROMPT_VERSION,
                        }, ensure_ascii=False) + "\n")
                        labels[comment_key] = answer["sentiment"]
                        if answer.get("probabilities"):
                            probs[comment_key] = answer["probabilities"]
                    sink.flush()
                if done % 20 == 0:
                    print(f"{done}/{len(batches)} batches")
    summarize(comments, labels, args.summary, probs)


if __name__ == "__main__":
    main()
