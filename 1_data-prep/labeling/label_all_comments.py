"""Label the sentiment of every crawled comment or post through OpenRouter.

Three sources:
- thai (default): the archived Thai campaign comments in archive/1_data-prep/apify/data/social_comments_crawled.jsonl.
- bluesky: every post in data/bluesky/<topic>/posts.jsonl. Each topic's
  sentiment target comes from topics/bluesky.json; posts are labeled
  toward that target, with a fourth label, "irrelevant", for posts that are not about
  the topic. A reply carries its parent's text as context, and a quote the text of the
  post it quotes when that post was crawled. Posts with no text are
  not labeled and do not count toward the ratios; they stay in the cascade.
- facebook: comments crawled by run_reply_crawl.py --topics. Topics come from --topics-file
  (default topics/topics.json); an entry may add "sentiment_target" (default: the topic
  name) and "background". Labels: positive, negative, neutral, not_related. A reply
  carries its parent's text as context. Sticker- or GIF-only comments are not labeled.
- x: the label_pool rows of x/clean_replies.py's output (data/x/clean/replies.jsonl), with
  the same four labels and each topic's target and background from --topics-file. A reply
  carries its parent's text (the seed post's, for a direct reply) as context. --topic takes
  the topic name as written in the topics file.

Outputs (resumable; rerun to fill gaps). Rows hold no author or text.
- thai:    archive/1_data-prep/apify/data/comment_sentiment_labels.jsonl and campaign_sentiment_summary_full.csv
- bluesky: data/bluesky/labels/post_sentiment_labels.jsonl and
           data/bluesky/labels/topic_sentiment_summary.csv (gitignored)
- facebook: data/facebook/labels/ (gitignored): comment_sentiment_labels.jsonl,
           topic_sentiment_summary.csv, and comments_labeled.csv, which joins text and
           label for reading in Excel.
The summary CSV has the same ratio columns for every source; for bluesky and facebook
the ratios are over relevant items only.

Usage:
  python label_all_comments.py                                    # thai: label + summarize
  python label_all_comments.py --source bluesky --dry-run         # plan only, no API calls
  python label_all_comments.py --source bluesky --topic jaguar-copy-nothing --limit 50
  python label_all_comments.py --source bluesky --summarize-only  # no API calls
  python label_all_comments.py --source facebook --limit 50       # trial on 50 comments
  python label_all_comments.py --source facebook                  # everything
  python label_all_comments.py --source x --model typesafe/jev-1.16 --limit 20   # trial, 20 per topic
  python label_all_comments.py --source x --model typesafe/jev-1.16              # the whole pool

x outputs go to data/x/labels/ (gitignored): reply_sentiment_labels.jsonl,
topic_sentiment_summary.csv and replies_labeled.csv.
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
from dataclasses import dataclass
from pathlib import Path
from threading import Lock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from paths import BLUESKY, CRAWL4AI, FACEBOOK, THAI_ARCHIVE, TOPICS, X  # noqa: E402

DEFAULT_MODEL = "openai/gpt-6-luna-decisions"
URL_RE = re.compile(r"(?i)\b(?:https?://|www\.)\S+")
MENTION_RE = re.compile(r"(?<!\w)@[A-Za-z0-9_.-]+")
# Whole lines of Facebook interface text that the crawler leaves in a comment.
FACEBOOK_UI_LINE = re.compile(
    r"GIPHY|media\.tenor\.com|แฟนหน้าใหม่|เนื้อหาที่สร้างโดย AI|ดูต้นฉบับ \(.*\)"
    r"|วัน\S+ที่ \d+ \S+ \d{4} เวลา \d+:\d+ น\."
)


@dataclass(frozen=True)
class Spec:
    """What one source is labeled for: label set, criteria and prompts."""

    prompt_version: str
    criteria: dict[str, str]  # label -> description, in output order
    sentiments: tuple[str, ...]  # the labels that count toward the sentiment ratios
    system: str
    instructions: str  # per-item instruction for the Decisions API; {qid} is replaced

    @property
    def labels(self) -> tuple[str, ...]:
        return tuple(self.criteria)


THAI = Spec(
    prompt_version="deedy-comment-sentiment-v1",
    criteria={
        "positive": "praise, desire to buy, enjoyment, support",
        "neutral": "question, tagging a friend, information, off-topic, or no clear attitude",
        "negative": "complaint, criticism, mockery, distrust, anger",
    },
    sentiments=("positive", "neutral", "negative"),
    system="""You label the sentiment of Thai social-media comments about a marketing campaign.
For each comment, decide the commenter's attitude toward the campaign, brand, or product:
- positive: praise, desire to buy, enjoyment, support
- negative: complaint, criticism, mockery, distrust, anger
- neutral: questions, tagging friends, information, off-topic, or no clear attitude
Read sarcasm and Thai slang by intent, not surface words. Emoji-only comments count by their evident tone.
Return one JSON object {"labels": [{"id": <id>, "sentiment": "positive|neutral|negative"}, ...]} covering every id, and nothing else.""",
    instructions="Sentiment of comment [{qid}] toward the campaign, brand, or product. "
                 "Judge sarcasm and Thai slang by intent; judge emoji-only comments by evident tone.",
)

BLUESKY_SPEC = Spec(
    prompt_version="deedy-bluesky-sentiment-v2",
    criteria={
        "positive": "approval, praise, support, sympathy or enjoyment toward the target",
        "neutral": "about the topic but no clear attitude toward the target: news, questions, jokes without a stance",
        "negative": "criticism, mockery, anger, distrust or disgust toward the target",
        "irrelevant": "not about the topic at all (another meaning of the keyword, spam, an unrelated thread)",
    },
    sentiments=("positive", "neutral", "negative"),
    system="""You label English Bluesky posts about a news topic or brand campaign.
Each request names the topic and the sentiment target. For each post, decide the author's attitude toward that target:
- positive: approval, praise, support, sympathy or enjoyment toward the target
- negative: criticism, mockery, anger, distrust or disgust toward the target
- neutral: about the topic but no clear attitude toward the target (news, questions, jokes without a stance)
- irrelevant: not about the topic at all (another meaning of the keyword, spam, an unrelated thread)
A post marked "replying to" answers that text, and a post marked "quoting" comments on that text: read the post in that context.
Read sarcasm and irony by intent, not surface words. Emoji-only posts count by their evident tone.
Return one JSON object {"labels": [{"id": <id>, "sentiment": "positive|neutral|negative|irrelevant"}, ...]} covering every id, and nothing else.""",
    instructions="Attitude of post [{qid}] toward the sentiment target, or irrelevant if it is not about the topic. "
                 "Read a reply or quote in the context of the text it answers or quotes; judge sarcasm by intent.",
)


FACEBOOK_SPEC = Spec(
    prompt_version="deedy-facebook-sentiment-v3",
    criteria={
        "positive": "approval, praise, enjoyment, excitement or support toward the target",
        "negative": "criticism, disappointment, mockery, anger or distrust toward the target",
        "neutral": "about the topic but no clear attitude toward the target: questions, facts, suggestions or "
                   "requests that do not judge it, or tagging a friend",
        "not_related": "advertising, spam, scams, or anything not about the topic, "
                       "including replies that only argue with or joke about another commenter",
    },
    sentiments=("positive", "neutral", "negative"),
    system="""You label Facebook comments, in any language, on a post about one topic.
Each request names the topic and the sentiment target. For each comment, decide the commenter's attitude toward that target, not toward other commenters:
- positive: approval, praise, enjoyment, excitement or support toward the target
- negative: criticism, disappointment, mockery, anger or distrust toward the target
- neutral: about the topic but no clear attitude toward the target (questions, facts, suggestions or requests that do not judge it, or tagging a friend)
- not_related: advertising, spam, scams, or anything not about the topic, including replies that only argue with or joke about another commenter
A comment marked "replying to" answers that text: read it in that context. A reply that only agrees takes the attitude of the text it answers, so "yes" to a neutral request is neutral. A reply that defends the target against criticism is positive. A reply often starts with the name of the person it answers; ignore that name.
Read sarcasm and irony by intent, not surface words. Emoji-only comments count by their evident tone.
Return one JSON object {"labels": [{"id": <id>, "sentiment": "positive|negative|neutral|not_related"}, ...]} covering every id, and nothing else.""",
    instructions="Attitude of comment [{qid}] toward the sentiment target, not toward other commenters; not_related if "
                 "it is advertising, spam or not about the topic. A reply that only agrees takes the attitude of the "
                 "text it answers, so 'yes' to a neutral request is neutral. A reply that defends the target against "
                 "criticism is positive. Ignore the name a reply starts with; judge sarcasm by intent.",
)


X_SPEC = Spec(
    prompt_version="deedy-x-sentiment-v1",
    criteria=FACEBOOK_SPEC.criteria,
    sentiments=("positive", "neutral", "negative"),
    system="""You label replies on X (Twitter), in English, in the conversation under a post about one topic.
Each request names the topic, the sentiment target and the event's background. For each reply, decide the author's attitude toward that target, not toward other users:
- positive: approval, praise, enjoyment, excitement or support toward the target
- negative: criticism, disappointment, mockery, anger or distrust toward the target
- neutral: about the topic but no clear attitude toward the target (questions, facts, suggestions or requests that do not judge it, or tagging a friend)
- not_related: advertising, spam, scams, or anything not about the topic, including replies that only argue with or joke about another user
A reply marked "replying to" answers that text: read it in that context. A reply that only agrees takes the attitude of the text it answers, so "yes" to a neutral request is neutral. A reply that defends the target against criticism is positive. "@user" stands for another account.
Read sarcasm, irony and memes by intent, not surface words. Emoji-heavy replies count by their evident tone.
Return one JSON object {"labels": [{"id": <id>, "sentiment": "positive|negative|neutral|not_related"}, ...]} covering every id, and nothing else.""",
    instructions="Attitude of reply [{qid}] toward the sentiment target, not toward other users; not_related if "
                 "it is advertising, spam or not about the topic. A reply that only agrees takes the attitude of the "
                 "text it answers. A reply that defends the target against criticism is positive. Judge sarcasm by intent.",
)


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


def clean(text: str, limit: int = 500) -> str:
    text = MENTION_RE.sub("@user", URL_RE.sub("[URL]", text))
    return " ".join(text.split())[:limit]


def load_comments(path: Path) -> list[dict]:
    """Thai: one row per unique comment; the crawl repeats some comments verbatim (same id and text)."""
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
                "header": f"Campaign: {thread['topic']}",
            })
    return rows


def read_jsonl(path: Path) -> list[dict]:
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:  # a line cut off by an interrupted crawl
            pass
    return rows


def topic_header(topic: dict) -> str:
    """The state's opening lines for one topic: its slug, sentiment target and event background."""
    header = f"Topic: {topic['slug']}\nSentiment target: {topic['sentiment_target']}"
    if topic.get("background"):
        header += f"\nBackground: {topic['background']}"
    return header


def load_bluesky(data_dir: Path, topics_path: Path, only: list[str]) -> list[dict]:
    """Bluesky: one row per post with text. Topics whose sentiment target is still TBD are skipped."""
    rows = []
    for topic in json.loads(topics_path.read_text(encoding="utf-8")):
        slug, target = topic["slug"], topic.get("sentiment_target", "TBD")
        if only and slug not in only:
            continue
        posts_path = data_dir / slug / "posts.jsonl"
        if not posts_path.exists():
            print(f"skip {slug}: not crawled", file=sys.stderr)
            continue
        if not target or target == "TBD":
            print(f"skip {slug}: sentiment_target is TBD in {topics_path.name}", file=sys.stderr)
            continue
        posts = read_jsonl(posts_path)
        text_of = {p["post_id"]: p.get("text") or "" for p in posts}
        header = topic_header(topic)
        for post in posts:
            text = (post.get("text") or "").strip()
            if not text:  # image/video-only or bare quote: nothing for the model to read
                continue
            parent = text_of.get(post.get("parent_id") or "")
            quoted = text_of.get(post.get("quote_of") or "")
            rows.append({
                "key": post["post_id"],
                "topic": slug,
                "platform": "Bluesky",
                "text_sha256": sha256(text),
                "text": clean(text),
                "context": clean(parent, 200) if parent else "",
                "quoting": clean(quoted, 200) if quoted else "",
                "header": header,
            })
    return rows


def facebook_text(text: str) -> str:
    """The comment without interface lines; empty when it was only a sticker or GIF."""
    return "\n".join(line for line in text.split("\n") if not FACEBOOK_UI_LINE.fullmatch(line.strip())).strip()


def load_facebook(crawl_dir: Path, topics_path: Path, only: list[str]) -> list[dict]:
    """Facebook: one row per comment with text, from the crawl's one file per topic."""
    sys.path.insert(0, str(CRAWL4AI))
    from run_reply_crawl import slug as slug_of  # names the crawl's output files

    rows = []
    for topic in json.loads(topics_path.read_text(encoding="utf-8-sig")):
        slug = slug_of(topic["topic"])
        if only and slug not in only:
            continue
        path = crawl_dir / f"facebook_{slug}.jsonl"
        if not path.exists():
            print(f"skip {slug}: {path} not found", file=sys.stderr)
            continue
        comments = read_jsonl(path)
        text_of = {c["comment_id"]: facebook_text(c["comment_text"]) for c in comments}
        header = topic_header({
            "slug": topic["topic"],
            "sentiment_target": topic.get("sentiment_target") or topic["topic"],
            "background": topic.get("background"),
        })
        for comment in comments:
            text = text_of[comment["comment_id"]]
            if not text:
                continue
            parent = text_of.get(comment.get("parent_comment_id") or "")
            rows.append({
                "key": comment["id"],
                "topic": slug,
                "platform": "Facebook",
                "text_sha256": sha256(text),
                "text": clean(text),
                "context": clean(parent, 200) if parent else "",
                "header": header,
                "reply_depth": comment.get("reply_depth"),
                "commented_at": comment.get("commented_at"),
            })
        print(f"{slug}: {len(comments)} comments, {sum(not t for t in text_of.values())} without text skipped")
    return rows


def load_x(clean_path: Path, topics_path: Path, only: list[str]) -> list[dict]:
    """X: the label_pool rows of clean_replies.py's output. A reply carries its parent's text,
    the seed post's for a direct reply, as context, even when the parent is out of the pool."""
    topics = {t["topic"]: t for t in json.loads(topics_path.read_text(encoding="utf-8"))}
    posts = read_jsonl(clean_path)
    text_of = {p["id"]: p["text"] for p in posts}
    rows = []
    for post in posts:
        if not post["label_pool"] or (only and post["topic"] not in only):
            continue
        topic = topics[post["topic"]]
        parent = text_of.get(post.get("parent_id") or "")
        rows.append({
            "key": post["id"],
            "topic": post["topic"],
            "platform": "X",
            "text_sha256": sha256(post["text"]),
            "text": clean(post["text"]),
            "context": clean(parent, 300) if parent else "",
            "header": topic_header({"slug": topic["topic"], "sentiment_target": topic.get("sentiment_target") or topic["topic"],
                                    "background": topic.get("background")}),
            "reply_depth": post.get("depth"),
            "commented_at": post.get("created_at"),
        })
    print(f"x: {len(rows)} replies in the label pool of {len(posts)} posts")
    return rows


def write_labeled_csv(comments: list[dict], labels: dict[str, str], probs: dict[str, dict], out: Path) -> None:
    """Text next to its label and the model's probability for it, for reading in Excel."""
    with out.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["key", "topic", "commented_at", "reply_depth", "replying_to", "text", "sentiment", "confidence"])
        for row in comments:
            label = labels.get(row["key"])
            if label:
                confidence = probs.get(row["key"], {}).get(label)
                w.writerow([row["key"], row["topic"], row["commented_at"], row["reply_depth"], row["context"],
                            row["text"], label, "" if confidence is None else round(confidence, 3)])
    print(f"wrote {out}")


def render(qid: str, row: dict) -> str:
    line = f"[{qid}] {row['text'] or '(empty)'}"
    if row.get("context"):
        line += f"\n    (replying to: {row['context']})"
    if row.get("quoting"):
        line += f"\n    (quoting: {row['quoting']})"
    return line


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


def call_decisions(batch: list[dict], *, spec: Spec, key: str, base_url: str, model: str,
                   retries: int = 4) -> dict[str, dict]:
    """Decisions API: one choice question per item; returns label plus probabilities."""
    numbered = {f"c{i}": row for i, row in enumerate(batch)}
    state = batch[0]["header"] + "\n" + "\n".join(render(qid, row) for qid, row in numbered.items())
    questions = {
        qid: {"type": "choice", "instructions": spec.instructions.format(qid=qid), "criteria": spec.criteria}
        for qid in numbered
    }
    url = base_url.rstrip("/") + "/decisions"  # was /alpha/decisions before OpenRouter moved it
    for attempt in range(1, retries + 1):
        try:
            answers = post_json(url, {"model": model, "state": state, "questions": questions}, key)["answers"]
            out = {
                row["key"]: {"sentiment": answers[qid]["choice"], "probabilities": answers[qid]["probabilities"]}
                for qid, row in numbered.items()
                if answers.get(qid, {}).get("choice") in spec.labels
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


def call_openrouter(batch: list[dict], *, spec: Spec, key: str, base_url: str, model: str,
                    retries: int = 4) -> dict[str, str]:
    numbered = {str(i): row for i, row in enumerate(batch)}
    user = batch[0]["header"] + "\n\n" + "\n".join(render(i, row) for i, row in numbered.items())
    payload = {
        "model": model,
        "messages": [{"role": "system", "content": spec.system}, {"role": "user", "content": user}],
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
                if row and sentiment in spec.labels:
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


def pick_endpoint(endpoint: str, model: str, key: str, base_url: str):
    """The call for the model's endpoint. auto sends an empty chat request: OpenRouter answers
    a decisions model with a 400 that says so, and charges nothing for it."""
    if endpoint == "decisions" or (endpoint == "auto" and model.endswith("-decisions")):
        return call_decisions
    if endpoint == "chat":
        return call_openrouter
    try:
        post_json(base_url.rstrip("/") + "/chat/completions",
                  {"model": model, "messages": [{"role": "user", "content": "ok"}], "max_tokens": 1}, key)
    except urllib.error.HTTPError as error:
        if "decisions model" in error.read().decode("utf-8", "replace"):
            print(f"{model} is a decisions model: using {base_url.rstrip('/')}/decisions")
            return call_decisions
    return call_openrouter


def summarize(comments: list[dict], labels: dict[str, str], out: Path, spec: Spec,
              probs: dict[str, dict] | None = None) -> None:
    """Hard ratios count argmax labels; Soft_* ratios average label probabilities when available.
    Ratios are over the sentiment labels only, so irrelevant posts don't dilute them."""
    probs = probs or {}
    by_topic: dict[str, Counter] = defaultdict(Counter)
    soft: dict[str, Counter] = defaultdict(Counter)
    totals = Counter(row["topic"] for row in comments)
    for row in comments:
        if row["key"] in labels:
            by_topic[row["topic"]][labels[row["key"]]] += 1
        for sentiment, prob in probs.get(row["key"], {}).items():
            if sentiment in spec.sentiments:
                soft[row["topic"]][sentiment] += prob
    extra = [label for label in spec.labels if label not in spec.sentiments]
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["Topic", "Total_Comments", "Positive_Comments", "Neutral_Comments", "Negative_Comments",
                    "Positive_Ratio", "Neutral_Ratio", "Negative_Ratio", "Labeled_Comments",
                    "Soft_Positive_Ratio", "Soft_Neutral_Ratio", "Soft_Negative_Ratio"]
                   + [f"{label.capitalize()}_Comments" for label in extra])
        for topic in sorted(totals):
            c = by_topic[topic]
            n = sum(c[s] for s in spec.sentiments) or 1
            w.writerow([topic, totals[topic], c["positive"], c["neutral"], c["negative"],
                        round(c["positive"] / n, 4), round(c["neutral"] / n, 4), round(c["negative"] / n, 4),
                        sum(c.values())]
                       + [round(soft[topic][s] / (sum(soft[topic].values()) or 1), 4) if soft[topic] else ""
                          for s in ("positive", "neutral", "negative")]
                       + [c[label] for label in extra])
            dropped = "".join(f" {label}={c[label]}" for label in extra)
            print(f"{topic}: labeled {sum(c.values())}/{totals[topic]} "
                  f"pos={c['positive'] / n:.3f} neu={c['neutral'] / n:.3f} neg={c['negative'] / n:.3f}{dropped}")
    print(f"wrote {out}")


def main() -> None:
    load_root_env()
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source", choices=["thai", "bluesky", "facebook", "x"], default="thai")
    parser.add_argument("--input", type=Path,
                        help="thai: comments JSONL; bluesky and facebook: crawl data directory (default: the usual location)")
    parser.add_argument("--labels", type=Path)
    parser.add_argument("--summary", type=Path)
    parser.add_argument("--topic", action="append", default=[], help="bluesky and facebook: only this topic slug (repeatable)")
    parser.add_argument("--topics-file", type=Path, default=TOPICS / "topics.json",
                        help="facebook: the topics JSON given to run_reply_crawl.py")
    parser.add_argument("--limit", type=int, help="label at most this many pending items per topic (for trials)")
    parser.add_argument("--model", default=os.environ.get("LABEL_MODEL_NAME") or DEFAULT_MODEL)
    parser.add_argument("--endpoint", choices=["auto", "chat", "decisions"],
                        default=os.environ.get("LABEL_ENDPOINT") or "auto",
                        help="auto asks OpenRouter whether the model is a decisions model (e.g. typesafe/jev-1.16)")
    parser.add_argument("--batch-size", type=int, default=25)
    parser.add_argument("--concurrency", type=int, default=6)
    parser.add_argument("--summarize-only", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    if args.source == "thai":
        spec = THAI
        comments = load_comments(args.input or THAI_ARCHIVE / "social_comments_crawled.jsonl")
        labels_path = args.labels or THAI_ARCHIVE / "comment_sentiment_labels.jsonl"
        summary_path = args.summary or THAI_ARCHIVE / "campaign_sentiment_summary_full.csv"
    elif args.source == "x":
        spec = X_SPEC
        comments = load_x(args.input or X / "clean" / "replies.jsonl", args.topics_file, args.topic)
        labels_path = args.labels or X / "labels" / "reply_sentiment_labels.jsonl"
        summary_path = args.summary or X / "labels" / "topic_sentiment_summary.csv"
    elif args.source == "facebook":
        spec = FACEBOOK_SPEC
        data_dir = args.input or FACEBOOK
        comments = load_facebook(data_dir, args.topics_file, args.topic)
        labels_path = args.labels or data_dir / "labels" / "comment_sentiment_labels.jsonl"
        summary_path = args.summary or data_dir / "labels" / "topic_sentiment_summary.csv"
    else:
        spec = BLUESKY_SPEC
        data_dir = args.input or BLUESKY
        comments = load_bluesky(data_dir, TOPICS / "bluesky.json", args.topic)
        labels_path = args.labels or data_dir / "labels" / "post_sentiment_labels.jsonl"
        summary_path = args.summary or data_dir / "labels" / "topic_sentiment_summary.csv"

    labels: dict[str, str] = {}
    probs: dict[str, dict] = {}
    if labels_path.exists():
        for line in labels_path.open(encoding="utf-8"):
            row = json.loads(line)
            if row.get("model") == args.model and row.get("prompt_version") == spec.prompt_version:
                labels[row["key"]] = row["sentiment"]
                if row.get("probabilities"):
                    probs[row["key"]] = row["probabilities"]
    pending = [row for row in comments if row["key"] not in labels]
    batches: list[list[dict]] = []
    for topic in sorted({row["topic"] for row in pending}):
        rows = [row for row in pending if row["topic"] == topic][: args.limit]
        batches += [rows[i:i + args.batch_size] for i in range(0, len(rows), args.batch_size)]
    queued = sum(len(b) for b in batches)
    print(f"source={args.source} items={len(comments)} labeled={len(labels)} pending={len(pending)} "
          f"queued={queued} batches={len(batches)} model={args.model}")

    if args.dry_run:
        if batches:
            print("\n--- first request, as the model sees it ---")
            print(batches[0][0]["header"] + "\n" + "\n".join(render(str(i), r) for i, r in enumerate(batches[0][:5])))
        return
    if batches and not args.summarize_only:
        key = os.environ.get("OPENROUTER_API_KEY") or os.environ.get("LLM_API_KEY")
        if not key:
            sys.exit("OPENROUTER_API_KEY is required (or use --summarize-only)")
        base_url = os.environ.get("LLM_BASE_URL", "https://openrouter.ai/api/v1")
        labels_path.parent.mkdir(parents=True, exist_ok=True)
        lock = Lock()
        with ThreadPoolExecutor(max_workers=args.concurrency) as pool, labels_path.open("a", encoding="utf-8") as sink:
            call = pick_endpoint(args.endpoint, args.model, key, base_url)
            futures = [pool.submit(call, b, spec=spec, key=key, base_url=base_url, model=args.model) for b in batches]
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
                            "model": args.model, "prompt_version": spec.prompt_version,
                        }, ensure_ascii=False) + "\n")
                        labels[comment_key] = answer["sentiment"]
                        if answer.get("probabilities"):
                            probs[comment_key] = answer["probabilities"]
                    sink.flush()
                if done % (5 if args.source == "facebook" else 20) == 0 or done == len(batches):
                    print(f"{done}/{len(batches)} batches", flush=True)
    summarize(comments, labels, summary_path, spec, probs)
    if args.source in ("facebook", "x"):
        name = "replies_labeled.csv" if args.source == "x" else "comments_labeled.csv"
        write_labeled_csv(comments, labels, probs, summary_path.with_name(name))


if __name__ == "__main__":
    main()
