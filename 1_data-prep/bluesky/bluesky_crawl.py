"""Crawl English Bluesky discussion of each topic in topics/bluesky.json, with cascade structure.

Per topic, five resumable stages:
  1. search   - posts matching the topic queries in its date window (needs login to page)
  2. threads  - full reply trees under the most-engaged roots
  3. quotes   - quote posts of the most-quoted posts
  4. reposts  - who reposted the most-reposted posts
  5. profiles - bio, follower/follow/post counts and account age of every author/reposter

Outputs, per topic, in 1_data-prep/data/bluesky/<slug>/:
  posts.jsonl     one row per post: text, timestamps, counts, parent/root/quote links
  reposts.jsonl   one row per (post, reposter)
  profiles.jsonl  one row per account
Every DID and post URI is replaced by a salted hash (author_id, post_id). The mapping back
to real URIs/DIDs lives only in data/bluesky/private/ (gitignored): it is needed to re-crawl and to
honor deletion requests, and must not be shared.

Login: put BSKY_HANDLE and BSKY_APP_PASSWORD (an app password, not the account password)
in .env at the repo root or next to this file. Without them, stages 2-5 still run against
the public AppView, but search returns only its first page.

Usage:
  python bluesky_crawl.py check-auth
  python bluesky_crawl.py crawl                      # all topics (needs: pip install requests tqdm)
  python bluesky_crawl.py crawl --topic jaguar-copy-nothing --max-search 300
  python bluesky_crawl.py summary
"""

from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
import secrets
import sys
import time
from pathlib import Path
from typing import Any, Iterable, Iterator

import requests
from tqdm import tqdm

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from paths import BLUESKY as DATA, TOPICS  # noqa: E402

TOPICS_FILE = TOPICS / "bluesky.json"
PRIVATE = DATA / "private"
PUBLIC_APPVIEW = "https://public.api.bsky.app"
SEARCH_APPVIEW = "https://api.bsky.app"  # serves the first search page without login
ENTRYWAY = "https://bsky.social"
USER_AGENT = "deedy-research-crawler/0.1"


# ---------------------------------------------------------------- pseudonymization

def load_salt() -> bytes:
    path = PRIVATE / "salt.txt"
    if not path.exists():
        PRIVATE.mkdir(parents=True, exist_ok=True)
        path.write_text(secrets.token_hex(32), encoding="utf-8")
    return path.read_text(encoding="utf-8").strip().encode()


class Pseudonymizer:
    def __init__(self, salt: bytes):
        self.salt = salt

    def __call__(self, value: str | None) -> str | None:
        if not value:
            return None
        return hmac.new(self.salt, value.encode(), hashlib.sha256).hexdigest()[:20]


# ---------------------------------------------------------------- normalization

def quoted_uri(embed: dict[str, Any] | None) -> str | None:
    if not embed:
        return None
    kind = embed.get("$type", "")
    if kind == "app.bsky.embed.record":
        return (embed.get("record") or {}).get("uri")
    if kind == "app.bsky.embed.recordWithMedia":
        return ((embed.get("record") or {}).get("record") or {}).get("uri")
    return None


def media_kind(embed: dict[str, Any] | None) -> str | None:
    if not embed:
        return None
    kind = embed.get("$type", "")
    if kind == "app.bsky.embed.recordWithMedia":
        return media_kind(embed.get("media"))
    return {"app.bsky.embed.images": "images", "app.bsky.embed.video": "video",
            "app.bsky.embed.external": "link"}.get(kind)


def facets(record: dict[str, Any], pseudo: Pseudonymizer) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {"hashtags": [], "links": [], "mentions": []}
    for facet in record.get("facets") or []:
        for feature in facet.get("features") or []:
            kind = feature.get("$type", "")
            if kind.endswith("#tag"):
                out["hashtags"].append(feature.get("tag", ""))
            elif kind.endswith("#link"):
                out["links"].append(feature.get("uri", ""))
            elif kind.endswith("#mention"):
                out["mentions"].append(pseudo(feature.get("did")) or "")
    embed = record.get("embed") or {}
    if embed.get("$type") == "app.bsky.embed.external":
        out["links"].append((embed.get("external") or {}).get("uri", ""))
    return out


def normalize_post(view: dict[str, Any], topic: str, source: str, pseudo: Pseudonymizer) -> dict[str, Any]:
    """Map an app.bsky.feed.defs#postView to a de-identified row."""
    record = view.get("record") or {}
    reply = record.get("reply") or {}
    return {
        "post_id": pseudo(view["uri"]),
        "topic": topic,
        "source": source,
        "author_id": pseudo((view.get("author") or {}).get("did")),
        "text": record.get("text", ""),
        "created_at": record.get("createdAt"),
        "indexed_at": view.get("indexedAt"),
        "langs": record.get("langs") or [],
        "parent_id": pseudo((reply.get("parent") or {}).get("uri")),
        "root_id": pseudo((reply.get("root") or {}).get("uri")),
        "quote_of": pseudo(quoted_uri(record.get("embed"))),
        "media": media_kind(record.get("embed")),
        **facets(record, pseudo),
        "reply_count": view.get("replyCount", 0),
        "repost_count": view.get("repostCount", 0),
        "like_count": view.get("likeCount", 0),
        "quote_count": view.get("quoteCount", 0),
        "labels": [label.get("val") for label in view.get("labels") or []],
    }


def normalize_profile(view: dict[str, Any], pseudo: Pseudonymizer) -> dict[str, Any]:
    return {
        "author_id": pseudo(view["did"]),
        "bio": view.get("description", ""),
        "followers_count": view.get("followersCount"),
        "follows_count": view.get("followsCount"),
        "posts_count": view.get("postsCount"),
        "account_created_at": view.get("createdAt"),
        "has_avatar": bool(view.get("avatar")),
        "labels": [label.get("val") for label in view.get("labels") or []],
    }


def flatten_thread(node: dict[str, Any]) -> Iterator[dict[str, Any]]:
    """Yield every postView in a getPostThread tree (parents and replies), skipping
    not-found and blocked nodes."""
    stack = [node]
    seen: set[str] = set()
    while stack:
        current = stack.pop()
        if not isinstance(current, dict) or "post" not in current:
            continue
        uri = current["post"]["uri"]
        if uri not in seen:
            seen.add(uri)
            yield current["post"]
        if current.get("parent"):
            stack.append(current["parent"])
        stack.extend(current.get("replies") or [])


# ---------------------------------------------------------------- API client

def load_env() -> None:
    for path in (HERE / ".env", REPO / ".env"):
        if path.exists():
            for line in path.read_text(encoding="utf-8").splitlines():
                key, sep, value = line.partition("=")
                if sep and key.strip() and not key.strip().startswith("#"):
                    os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


class Client:
    def __init__(self, handle: str | None, password: str | None, pause: float = 0.2):
        self.http = requests.Session()
        self.http.headers["User-Agent"] = USER_AGENT
        self.pause = pause
        self.handle, self.password = handle, password
        self.access = self.refresh = None
        self.base = PUBLIC_APPVIEW
        if handle and password:
            self._login()

    @property
    def authed(self) -> bool:
        return self.access is not None

    def _login(self) -> None:
        r = self.http.post(f"{ENTRYWAY}/xrpc/com.atproto.server.createSession",
                           json={"identifier": self.handle, "password": self.password}, timeout=30)
        r.raise_for_status()
        body = r.json()
        self.access, self.refresh = body["accessJwt"], body["refreshJwt"]
        services = (body.get("didDoc") or {}).get("service") or []
        self.base = next((s["serviceEndpoint"] for s in services if s.get("id") == "#atproto_pds"), ENTRYWAY)

    def _refresh(self) -> None:
        r = self.http.post(f"{ENTRYWAY}/xrpc/com.atproto.server.refreshSession",
                           headers={"Authorization": f"Bearer {self.refresh}"}, timeout=30)
        if r.ok:
            body = r.json()
            self.access, self.refresh = body["accessJwt"], body["refreshJwt"]
        else:
            self._login()

    def get(self, method: str, params: dict[str, Any] | list[tuple[str, Any]], base: str | None = None) -> dict[str, Any]:
        problem = ""
        for attempt in range(8):
            headers = {"Authorization": f"Bearer {self.access}"} if self.authed and base is None else {}
            try:
                r = self.http.get(f"{base or self.base}/xrpc/{method}", params=params, headers=headers, timeout=60)
            except (requests.ConnectionError, requests.Timeout) as error:
                problem = repr(error)
                time.sleep(min(60, 2 ** attempt))
                continue
            time.sleep(self.pause)
            problem = f"{r.status_code} {r.text[:200]}"
            if r.status_code == 429:
                reset = float(r.headers.get("ratelimit-reset", time.time() + 60))
                time.sleep(max(5.0, reset - time.time()))
                continue
            if r.status_code == 400 and self.authed and "ExpiredToken" in r.text:
                try:
                    self._refresh()
                except (requests.ConnectionError, requests.Timeout) as error:
                    problem = f"refresh failed: {error!r}"
                    time.sleep(min(60, 2 ** attempt))
                continue
            if r.status_code >= 500:
                time.sleep(2 ** attempt)
                continue
            r.raise_for_status()
            return r.json()
        raise RuntimeError(f"{method} kept failing: {problem}")

    def paginate(self, method: str, params: dict[str, Any], key: str, limit: int,
                 base: str | None = None) -> Iterator[dict[str, Any]]:
        cursor, count = None, 0
        while count < limit:
            page = self.get(method, {**params, **({"cursor": cursor} if cursor else {})}, base)
            items = page.get(key) or []
            for item in items[: limit - count]:
                yield item
            count += len(items)
            cursor = page.get("cursor")
            if not cursor or not items:
                return


# ---------------------------------------------------------------- storage

def read_jsonl(path: Path) -> list[dict[str, Any]]:
    """Read a JSONL file, skipping a last line cut off by an interrupted run."""
    if not path.exists():
        return []
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            pass
    return rows


class TopicStore:
    """Append-only JSONL files plus a state file, so a crawl can stop and resume anywhere."""

    def __init__(self, slug: str):
        self.dir = DATA / slug
        self.dir.mkdir(parents=True, exist_ok=True)
        PRIVATE.mkdir(parents=True, exist_ok=True)
        self.state_path = self.dir / "state.json"
        self.state: dict[str, Any] = json.loads(self.state_path.read_text(encoding="utf-8")) \
            if self.state_path.exists() else {}
        self.posts = {row["post_id"]: row for row in self._read("posts.jsonl")}
        self.uris = {row["post_id"]: row["uri"] for row in self._read_private(f"{slug}_uris.jsonl")}
        self.dids = {row["author_id"]: row["did"] for row in self._read_private(f"{slug}_dids.jsonl")}
        self.profiles = {row["author_id"] for row in self._read("profiles.jsonl")}
        self.slug = slug

    def _read(self, name: str) -> list[dict[str, Any]]:
        path = self.dir / name
        return read_jsonl(path)

    def _read_private(self, name: str) -> list[dict[str, Any]]:
        path = PRIVATE / name
        return read_jsonl(path)

    @staticmethod
    def _append(path: Path, rows: Iterable[dict[str, Any]]) -> None:
        with path.open("a", encoding="utf-8") as f:
            for row in rows:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")

    def done(self, stage: str, key: str = "_") -> bool:
        return key in self.state.get(stage, [])

    def mark(self, stage: str, key: str = "_") -> None:
        self.state.setdefault(stage, []).append(key)
        self.state_path.write_text(json.dumps(self.state), encoding="utf-8")

    def add_posts(self, views: Iterable[dict[str, Any]], source: str, pseudo: Pseudonymizer) -> int:
        new, uris, dids = [], [], []
        added = 0

        def flush() -> None:  # write as we go, so a crash keeps the pages already fetched
            self._append(self.dir / "posts.jsonl", new)
            self._append(PRIVATE / f"{self.slug}_uris.jsonl", uris)
            self._append(PRIVATE / f"{self.slug}_dids.jsonl", dids)
            new.clear(), uris.clear(), dids.clear()

        for view in views:
            row = normalize_post(view, self.slug, source, pseudo)
            if row["post_id"] in self.posts:
                continue
            self.posts[row["post_id"]] = row
            self.uris[row["post_id"]] = view["uri"]
            new.append(row)
            uris.append({"post_id": row["post_id"], "uri": view["uri"]})
            added += 1
            did = (view.get("author") or {}).get("did")
            if row["author_id"] and row["author_id"] not in self.dids:
                self.dids[row["author_id"]] = did
                dids.append({"author_id": row["author_id"], "did": did})
            if len(new) >= 100:
                flush()
        flush()
        return added

    def add_reposts(self, post_id: str, profiles: list[dict[str, Any]], pseudo: Pseudonymizer) -> None:
        rows, dids = [], []
        for profile in profiles:
            author_id = pseudo(profile["did"])
            rows.append({"post_id": post_id, "reposter_id": author_id})
            if author_id not in self.dids:
                self.dids[author_id] = profile["did"]
                dids.append({"author_id": author_id, "did": profile["did"]})
        self._append(self.dir / "reposts.jsonl", rows)
        self._append(PRIVATE / f"{self.slug}_dids.jsonl", dids)

    def add_profiles(self, views: list[dict[str, Any]], pseudo: Pseudonymizer) -> None:
        rows = [normalize_profile(v, pseudo) for v in views]
        rows = [r for r in rows if r["author_id"] not in self.profiles]
        self.profiles.update(r["author_id"] for r in rows)
        self._append(self.dir / "profiles.jsonl", rows)


# ---------------------------------------------------------------- stages

def engagement(row: dict[str, Any]) -> int:
    return row["reply_count"] + row["quote_count"] + row["repost_count"]


def bar(items: Iterable[Any], desc: str, total: int | None = None) -> tqdm:
    return tqdm(items, desc=f"  {desc}", total=total, unit="", leave=False, dynamic_ncols=True)


def stage_search(client: Client, store: TopicStore, topic: dict[str, Any], pseudo: Pseudonymizer, budget: int) -> None:
    limit = -(-budget // len(topic["queries"]))  # the topic's budget, split evenly across its queries
    for query in topic["queries"]:
        if store.done("search", query):
            continue
        params = {"q": query, "lang": "en", "sort": "latest", "limit": 100,
                  "since": f"{topic['since']}T00:00:00Z", "until": f"{topic['until']}T00:00:00Z"}
        if client.authed:
            found = bar(client.paginate("app.bsky.feed.searchPosts", params, "posts", limit),
                        f"search '{query}'", limit)
        else:  # the logged-out endpoint refuses any cursor
            found = client.get("app.bsky.feed.searchPosts", params, SEARCH_APPVIEW).get("posts") or []
        added = store.add_posts(found, "search", pseudo)
        tqdm.write(f"  search '{query}': +{added}")
        if client.authed:  # a logged-out first page is a preview; search again once logged in
            store.mark("search", query)


def stage_threads(client: Client, store: TopicStore, pseudo: Pseudonymizer, limit: int) -> None:
    roots: dict[str, int] = {}
    for row in store.posts.values():
        if row["source"] != "search":
            continue
        root = row["root_id"] or row["post_id"]
        roots[root] = max(roots.get(root, 0), engagement(row) if root == row["post_id"] else 1)
    todo = [r for r, _ in sorted(roots.items(), key=lambda kv: -kv[1]) if not store.done("threads", r)]
    todo = todo[: max(0, limit - len(store.state.get("threads", [])))]
    added = failed = 0
    progress = bar(todo, "threads")
    for root_id in progress:
        uri = store.uris.get(root_id)
        if uri:
            try:
                thread = client.get("app.bsky.feed.getPostThread", {"uri": uri, "depth": 1000, "parentHeight": 0})
                added += store.add_posts(flatten_thread(thread.get("thread") or {}), "thread", pseudo)
            except (requests.HTTPError, RuntimeError):  # deleted/blocked root, or the API kept failing
                failed += 1
            progress.set_postfix(posts=added, failed=failed)
        store.mark("threads", root_id)
    tqdm.write(f"  threads: {len(todo)} roots, +{added} posts, {failed} unavailable")


def top_posts(store: TopicStore, field: str, limit: int) -> list[str]:
    ranked = sorted((row for row in store.posts.values() if row[field] > 0), key=lambda r: -r[field])
    return [row["post_id"] for row in ranked[:limit]]


def stage_quotes(client: Client, store: TopicStore, pseudo: Pseudonymizer, posts: int, per_post: int) -> None:
    todo = [p for p in top_posts(store, "quote_count", posts) if not store.done("quotes", p)]
    added = 0
    progress = bar(todo, "quotes")
    for post_id in progress:
        quotes = client.paginate("app.bsky.feed.getQuotes", {"uri": store.uris[post_id], "limit": 100},
                                 "posts", per_post)
        try:
            added += store.add_posts(quotes, "quote", pseudo)
        except (requests.HTTPError, RuntimeError):  # deleted post, or the API kept failing
            pass
        progress.set_postfix(posts=added)
        store.mark("quotes", post_id)
    tqdm.write(f"  quotes: {len(todo)} quoted posts, +{added} posts")


def stage_reposts(client: Client, store: TopicStore, pseudo: Pseudonymizer, posts: int, per_post: int) -> None:
    todo = [p for p in top_posts(store, "repost_count", posts) if not store.done("reposts", p)]
    total = 0
    progress = bar(todo, "reposts")
    for post_id in progress:
        try:
            people = list(client.paginate("app.bsky.feed.getRepostedBy", {"uri": store.uris[post_id], "limit": 100},
                                          "repostedBy", per_post))
        except (requests.HTTPError, RuntimeError):  # deleted post, or the API kept failing
            people = []
        store.add_reposts(post_id, people, pseudo)
        total += len(people)
        progress.set_postfix(reposts=total)
        store.mark("reposts", post_id)
    tqdm.write(f"  reposts: {len(todo)} posts, +{total} reposts")


def stage_profiles(client: Client, store: TopicStore, pseudo: Pseudonymizer) -> None:
    missing = [did for author_id, did in store.dids.items() if author_id not in store.profiles and did]
    batches = [missing[i:i + 25] for i in range(0, len(missing), 25)]
    for batch in bar(batches, "profiles"):
        body = client.get("app.bsky.actor.getProfiles", [("actors", did) for did in batch])
        store.add_profiles(body.get("profiles") or [], pseudo)
        for did in batch:  # deleted/suspended accounts return nothing; don't ask again
            store.profiles.add(pseudo(did))
    tqdm.write(f"  profiles: {len(store.profiles)}")


# ---------------------------------------------------------------- CLI

def load_topics(selected: list[str]) -> list[dict[str, Any]]:
    topics = json.loads(TOPICS_FILE.read_text(encoding="utf-8"))
    if selected:
        unknown = set(selected) - {t["slug"] for t in topics}
        if unknown:
            sys.exit(f"unknown topic(s): {', '.join(sorted(unknown))}")
        topics = [t for t in topics if t["slug"] in selected]
    return topics


def make_client() -> Client:
    load_env()
    client = Client(os.environ.get("BSKY_HANDLE"), os.environ.get("BSKY_APP_PASSWORD"))
    if not client.authed:
        print("No BSKY_HANDLE/BSKY_APP_PASSWORD: search is limited to its first page.")
    return client


def cmd_crawl(args: argparse.Namespace) -> None:
    client = make_client()
    pseudo = Pseudonymizer(load_salt())
    for topic in tqdm(load_topics(args.topic), desc="topics", unit="topic", dynamic_ncols=True):
        tqdm.write(f"[{topic['slug']}]")
        store = TopicStore(topic["slug"])
        stage_search(client, store, topic, pseudo, args.max_search)
        stage_threads(client, store, pseudo, args.max_threads)
        stage_quotes(client, store, pseudo, args.max_quoted, args.max_quotes_per_post)
        stage_reposts(client, store, pseudo, args.max_reposted, args.max_reposts_per_post)
        stage_profiles(client, store, pseudo)


def cmd_summary(args: argparse.Namespace) -> None:
    print(f"{'topic':28} {'posts':>6} {'search':>6} {'thread':>6} {'quote':>6} {'roots':>6} {'reposts':>8} {'profiles':>8}")
    for topic in load_topics(args.topic):
        directory = DATA / topic["slug"]
        if not directory.exists():
            continue
        posts = read_jsonl(directory / "posts.jsonl")
        reposts = directory / "reposts.jsonl"
        profiles = directory / "profiles.jsonl"
        count = lambda p: sum(1 for _ in p.open(encoding="utf-8")) if p.exists() else 0  # noqa: E731
        by_source = {s: sum(r["source"] == s for r in posts) for s in ("search", "thread", "quote")}
        roots = sum(r["parent_id"] is None for r in posts)
        print(f"{topic['slug']:28} {len(posts):>6} {by_source['search']:>6} {by_source['thread']:>6} "
              f"{by_source['quote']:>6} {roots:>6} {count(reposts):>8} {count(profiles):>8}")


def cmd_check_auth(_: argparse.Namespace) -> None:
    client = make_client()
    if client.authed:
        print(f"Logged in as {client.handle}; PDS {client.base}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    crawl = sub.add_parser("crawl")
    crawl.add_argument("--topic", action="append", default=[], help="topic slug (repeatable); default all")
    crawl.add_argument("--max-search", type=int, default=1500,
                       help="search posts per topic, split across its queries (threads and quotes come on top)")
    crawl.add_argument("--max-threads", type=int, default=300, help="reply trees per topic")
    crawl.add_argument("--max-quoted", type=int, default=100, help="posts whose quotes are fetched")
    crawl.add_argument("--max-quotes-per-post", type=int, default=500)
    crawl.add_argument("--max-reposted", type=int, default=100, help="posts whose reposters are fetched")
    crawl.add_argument("--max-reposts-per-post", type=int, default=1000)
    crawl.set_defaults(func=cmd_crawl)
    summary = sub.add_parser("summary")
    summary.add_argument("--topic", action="append", default=[])
    summary.set_defaults(func=cmd_summary)
    sub.add_parser("check-auth").set_defaults(func=cmd_check_auth)
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
