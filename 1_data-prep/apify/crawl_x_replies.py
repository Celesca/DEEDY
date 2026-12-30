"""Crawl the reply tree of each topic's seed posts on X with an Apify Actor.

For every `ref` (an X post URL) in the topics file, this runs the Actor once over the post's
whole conversation, which returns the root post and the replies at every depth. Each row
carries `inReplyToId` (its parent), so the reply tree can be rebuilt.

--actor apidojo   apidojo/twitter-replies-scraper in search mode (conversation_id:<id>)
--actor xquik     xquik/x-reply-scraper, scope all; also gives depth and rootTweetId

Output, under paths.X / <actor> (gitignored: it holds user text and profiles):
  raw/<tweet id>.json      the tweets of one run, deduplicated by id
  pending/<tweet id>.txt   the Apify run id while a run is in flight
  runs.jsonl               one line per run: topic, ref, run id, rows, reply count, cost
  replies.jsonl            every row of every run, tagged with topic and seed tweet id
                           (rebuilt from raw/ at the end of each crawl)

A rerun skips refs whose raw file exists, and resumes a run left in pending/ instead of paying
for it again. Each run is capped on Apify's side with maxTotalChargeUsd.

Token: APIFY_API_TOKEN in the environment or in the repo's .env.

  python crawl_x_replies.py --actor xquik --dry-run --max-per-ref 2000        # plan and maximum cost
  python crawl_x_replies.py --actor xquik --only "Astronomer CEO kiss cam" --max-per-ref 100  # cheap test
  python crawl_x_replies.py --actor xquik --max-per-ref 2000 --budget-usd 20  # crawl every topic
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from tqdm import tqdm

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from paths import TOPICS, X  # noqa: E402

API = "https://api.apify.com/v2"
# Prices are USD at the Free tier when this was written; paid tiers are the same or a little less.
ACTORS = {
    # Tested: search mode returns replies at every depth. Free plan: 10 rows per run.
    "apidojo": {
        "id": "apidojo~twitter-replies-scraper",
        "price_item": 0.0004,
        "price_run": 0.016,  # one search query per seed post
        "input": lambda tid, n: {"tweetIds": [tid], "useSearch": True, "maxItems": n},
    },
    # Documents scope/depth/parentReplyId; needs a paid Apify plan. Apify platform usage is
    # billed on top of the per-row price, so the real cost is a little above the estimate.
    "xquik": {
        "id": "xquik~x-reply-scraper",
        "price_item": 0.00015,
        "price_run": 0.0,
        # "auto" reads the thread: on a 61-reply post it got 33 rows down to depth 4, where
        # "conversationSearch" stopped at 6 rows with no nested reply.
        "input": lambda tid, n: {"tweetIds": [tid], "collectionStrategy": "auto", "scope": "all",
                                 "includeOriginalPost": True, "sort": "oldest", "outputPreset": "nested",
                                 "maxItems": n},
    },
}
FINAL = {"SUCCEEDED", "FAILED", "ABORTED", "TIMED-OUT"}
STATUS_URL = re.compile(r"/status/(\d+)")


def tweet_id(ref: str) -> str:
    match = STATUS_URL.search(ref)
    if not match:
        raise SystemExit(f"not an X post URL: {ref}")
    return match.group(1)


def api_token() -> str:
    token = os.environ.get("APIFY_API_TOKEN")
    if not token:
        env = Path(__file__).resolve().parents[2] / ".env"
        if env.exists():
            for line in env.read_text(encoding="utf-8").splitlines():
                name, _, value = line.partition("=")
                if name.strip() == "APIFY_API_TOKEN":
                    token = value.strip().strip('"').strip("'")
    if not token:
        raise SystemExit("set APIFY_API_TOKEN in the environment or in .env")
    return token


def call(method: str, path: str, token: str, params: dict | None = None, body: dict | None = None, tries: int = 6):
    """One Apify API call, retried on 429 and 5xx. Returns the parsed JSON body."""
    url = f"{API}{path}" + (f"?{urllib.parse.urlencode(params)}" if params else "")
    data = json.dumps(body).encode() if body is not None else None
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    delay = 1.0
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, data=data, method=method, headers=headers),
                                        timeout=120) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            if (error.code != 429 and error.code < 500) or attempt == tries - 1:
                raise RuntimeError(f"{method} {path}: HTTP {error.code} {error.read().decode()[:300]}") from None
            time.sleep(float(error.headers.get("Retry-After") or delay))
        except urllib.error.URLError:
            if attempt == tries - 1:
                raise
            time.sleep(delay)
        delay *= 2


def start_run(actor: dict, tid: str, max_items: int, cap_usd: float, token: str) -> str:
    run_input = actor["input"](tid, max_items)
    run = call("POST", f"/acts/{actor['id']}/runs", token,
               params={"maxTotalChargeUsd": f"{cap_usd:.4f}", "maxItems": max_items + 1}, body=run_input)
    return run["data"]["id"]


def wait_run(run_id: str, token: str, poll: float, timeout: float, on_rows, every: float = 15.0) -> dict:
    """Poll the run until it ends, passing its row count so far to on_rows every `every` seconds."""
    start = time.time()
    last = -every
    while True:
        run = call("GET", f"/actor-runs/{run_id}", token)["data"]
        if run["status"] in FINAL:
            return run
        elapsed = time.time() - start
        if elapsed > timeout:
            raise TimeoutError(f"run {run_id} still {run['status']} after {timeout:.0f}s; rerun to resume it")
        if elapsed - last >= every:
            last = elapsed
            on_rows(call("GET", f"/datasets/{run['defaultDatasetId']}", token)["data"].get("itemCount") or 0)
        time.sleep(poll)


def dataset_items(dataset_id: str, token: str, page: int = 1000) -> list[dict]:
    items: list[dict] = []
    while True:
        batch = call("GET", f"/datasets/{dataset_id}/items", token,
                     params={"format": "json", "clean": "true", "offset": len(items), "limit": page})
        items += batch
        if len(batch) < page:
            return items


def tweets_of(items: list[dict]) -> list[dict]:
    """Keep tweets only (Actors can add notice items), one row per tweet id."""
    seen: dict[str, dict] = {}
    for item in items:
        if "id" in item and item.get("resultType") != "notice":
            seen.setdefault(str(item["id"]), item)
    return list(seen.values())


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--topics", type=Path, default=TOPICS / "topics.json")
    parser.add_argument("--actor", choices=sorted(ACTORS), default="apidojo")
    parser.add_argument("--out", type=Path, help="default: paths.X / <actor>")
    parser.add_argument("--max-per-ref", type=int, required=True, help="most replies to fetch per seed post")
    parser.add_argument("--budget-usd", type=float, default=10.0,
                        help="refuse to start if the most this crawl can cost is above this")
    parser.add_argument("--only", nargs="*", default=[], help="topic names to crawl (default: all)")
    parser.add_argument("--poll", type=float, default=5.0)
    parser.add_argument("--timeout", type=float, default=3600.0, help="seconds to wait for one run")
    parser.add_argument("--dry-run", action="store_true", help="print the plan and the maximum cost, call nothing")
    args = parser.parse_args()
    sys.stdout.reconfigure(line_buffering=True)  # show each line at once, even when piped
    if args.max_per_ref <= 0:
        raise SystemExit("--max-per-ref must be above 0: it is what caps the cost")
    actor = ACTORS[args.actor]
    args.out = args.out or X / args.actor  # one folder per Actor: their row schemas differ

    topics = json.loads(args.topics.read_text(encoding="utf-8"))
    seen: dict[str, str] = {}
    for t in topics:
        for ref in t.get("ref", []):
            tid = tweet_id(ref)
            if tid in seen:
                raise SystemExit(f"post {tid} is listed twice ({seen[tid]} and {t['topic']}); "
                                 "a repeat would count its replies twice")
            seen[tid] = t["topic"]
    every_ref = [(t["topic"], ref, tweet_id(ref)) for t in topics for ref in t.get("ref", [])]
    if args.only:
        unknown = set(args.only) - {t["topic"] for t in topics}
        if unknown:
            raise SystemExit(f"unknown topics: {sorted(unknown)}")
        topics = [t for t in topics if t["topic"] in args.only]
    raw_dir, pending_dir = args.out / "raw", args.out / "pending"
    plan = [(t["topic"], ref, tweet_id(ref)) for t in topics for ref in t.get("ref", [])]
    todo = [p for p in plan if not (raw_dir / f"{p[2]}.json").exists()]

    per_run = actor["price_run"] + (args.max_per_ref + 1) * actor["price_item"]  # +1: the root post
    most = len(todo) * per_run
    print(f"{args.actor}: {len(topics)} topics, {len(plan)} seed posts, "
          f"{len(plan) - len(todo)} already crawled, {len(todo)} to go, output in {args.out}")
    print(f"at most {len(todo)} x (${actor['price_run']} + {args.max_per_ref + 1} x ${actor['price_item']}) = ${most:.2f}")
    if most > args.budget_usd:
        raise SystemExit(f"over --budget-usd {args.budget_usd}; lower --max-per-ref or raise the budget")
    if args.dry_run:
        for topic, ref, _ in todo:
            print(f"  {topic}: {ref}")
        return

    token = api_token()
    raw_dir.mkdir(parents=True, exist_ok=True)
    pending_dir.mkdir(parents=True, exist_ok=True)
    by_topic: dict[str, list[tuple[str, str]]] = {}
    for topic, ref, tid in todo:
        by_topic.setdefault(topic, []).append((ref, tid))
    total_rows = 0
    for n, (topic, refs) in enumerate(by_topic.items(), 1):
        # One bar per topic: it counts seed posts; the postfix shows rows of the post in flight.
        bar = tqdm(refs, desc=f"[{n}/{len(by_topic)}] {topic}", unit="post", dynamic_ncols=True)
        topic_rows = 0
        for ref, tid in bar:
            line, rows = crawl_one(actor, args, topic, ref, tid, per_run, token, raw_dir, pending_dir,
                                   lambda k: bar.set_postfix_str(f"{topic_rows} rows, +{k} from this post"))
            topic_rows += rows
            bar.set_postfix_str(f"{topic_rows} rows")
            tqdm.write(line)
        bar.close()
        total_rows += topic_rows
        # Rebuilt after each topic so it can be read mid-crawl; raw/ already holds every finished post.
        write_replies(every_ref, raw_dir, args.out / "replies.jsonl")  # all topics, not just --only
    write_replies(every_ref, raw_dir, args.out / "replies.jsonl")
    print(f"done, {total_rows} rows this run; see the Apify billing page for the cost")


def crawl_one(actor: dict, args, topic: str, ref: str, tid: str, per_run: float, token: str,
              raw_dir: Path, pending_dir: Path, on_rows) -> tuple[str, int]:
    """Run, or resume, the Actor for one seed post and save its rows. Returns a log line and the row count."""
    pending = pending_dir / f"{tid}.txt"
    try:
        if pending.exists():
            run_id = pending.read_text().strip()
        else:
            run_id = start_run(actor, tid, args.max_per_ref, per_run, token)
            pending.write_text(run_id)
        run = wait_run(run_id, token, args.poll, args.timeout, on_rows)
        rows = tweets_of(dataset_items(run["defaultDatasetId"], token)) if run["status"] == "SUCCEEDED" else []
    except (RuntimeError, TimeoutError, urllib.error.URLError) as error:
        return f"    FAILED {ref}: {error} (rerun to retry)", 0
    root = next((r for r in rows if str(r["id"]) == tid), {})
    nested = sum(1 for r in rows if r.get("inReplyToId") and str(r["inReplyToId"]) != tid)
    record = {"actor": args.actor, "topic": topic, "ref": ref, "tweet_id": tid, "run_id": run_id,
              "status": run["status"], "rows": len(rows), "nested": nested,
              "root_reply_count": root.get("replyCount"), "usd": float(run.get("usageTotalUsd") or 0),
              "charged_events": run.get("chargedEventCounts")}
    with (args.out / "runs.jsonl").open("a", encoding="utf-8") as f:
        f.write(json.dumps(record) + "\n")
    pending.unlink()
    if run["status"] != "SUCCEEDED":
        return f"    {run['status']} {ref}: {run.get('statusMessage')}", 0
    (raw_dir / f"{tid}.json").write_text(json.dumps(rows, ensure_ascii=False), encoding="utf-8")
    note = ""
    if not root:
        note = "  (root post missing)"
    elif root.get("replyCount") == 0:
        note = "  (root has 0 replies: replies may be restricted, drop this ref)"
    return f"    {len(rows)} rows ({nested} nested) of {root.get('replyCount')} replies: {ref}{note}", len(rows)


def write_replies(plan: list[tuple[str, str, str]], raw_dir: Path, out: Path) -> None:
    """Rebuild replies.jsonl from every raw file, so a crash never leaves it half-written or doubled."""
    n = 0
    with out.open("w", encoding="utf-8") as f:
        for topic, _, tid in plan:
            path = raw_dir / f"{tid}.json"
            if path.exists():
                for row in json.loads(path.read_text(encoding="utf-8")):
                    f.write(json.dumps({"topic": topic, "seed_tweet_id": tid, **row}, ensure_ascii=False) + "\n")
                    n += 1
    print(f"{out}: {n} rows")


if __name__ == "__main__":
    main()
