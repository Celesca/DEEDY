"""Clean the crawled X reply trees into one pseudonymized file for the team.

Reads the raw files of crawl_x_replies.py (paths.X / <actor> / raw) for every ref in the topics
file and writes paths.X / clean / replies.jsonl: one row per post, root posts included, so the
reply trees stay whole for the cascade objective. Each row says whether it belongs to the
labeling pool and, if not, why:

  root       the seed post itself
  not_en     X does not tag it English
  no_text    nothing but @mentions, links, emoji or media once those are taken out
  repeat     the same account already posted the same text in this topic
  user_cap   the account already has --per-user replies in this topic's pool (earliest kept)

Nothing is sampled: the team picks its own rows from the pool.

Privacy: user ids, handles and reply ids become salted hashes (seed_url, the public seed post
from the topics file, is kept), @handles inside the text become
@user, e-mail addresses and phone numbers become [email] and [phone], and profile text (name, bio, location, pictures, links) is dropped. The salt is kept in
paths.X / pseudonym_salt.txt (gitignored) so reruns give the same pseudonyms; anyone with the
salt and the raw data can undo them, so share neither.

  python clean_replies.py                  # write the file and print a summary per topic
  python clean_replies.py --per-user 3
"""

from __future__ import annotations

import argparse
import collections
import hashlib
import hmac
import json
import re
import secrets
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from paths import TOPICS, X  # noqa: E402

STATUS_URL = re.compile(r"/status/(\d+)")
LEADING_MENTIONS = re.compile(r"^(?:\s*@\w+)+\s*")
MENTION = re.compile(r"@\w+")
URL = re.compile(r"https?://\S+")
EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b")
PHONE = re.compile(r"(?<!\w)\+?\d[\d ()-]{8,}\d(?!\w)")
LETTER = re.compile(r"[A-Za-z]")


class Pseudonyms:
    def __init__(self, salt_file: Path):
        if not salt_file.exists():
            salt_file.parent.mkdir(parents=True, exist_ok=True)
            salt_file.write_text(secrets.token_hex(32), encoding="utf-8")
        self.key = salt_file.read_text(encoding="utf-8").strip().encode()

    def __call__(self, kind: str, value) -> str | None:
        if value is None or value == "":
            return None
        digest = hmac.new(self.key, f"{kind}:{value}".encode(), hashlib.sha256).hexdigest()[:16]
        return f"{kind}_{digest}"


def iso(created_at: str | None) -> str | None:
    if not created_at:
        return None
    return datetime.strptime(created_at, "%a %b %d %H:%M:%S %z %Y").isoformat()


def clean_text(text: str) -> str:
    """Drop the @mentions X puts in front of a reply and any links; mask the other @handles,
    e-mail addresses and phone numbers."""
    text = URL.sub("", LEADING_MENTIONS.sub("", text))
    text = PHONE.sub("[phone]", EMAIL.sub("[email]", text))
    return re.sub(r"\s+", " ", MENTION.sub("@user", text)).strip()


def row_of(post: dict, topic: str, seed: str, pseudo: Pseudonyms, ids: set[str]) -> dict:
    author = post.get("author") or {}
    pid = str(post["id"])
    parent = str(post.get("parentReplyId") or post.get("inReplyToId") or "")
    return {
        "topic": topic,
        "seed_id": pseudo("t", seed),
        "id": pseudo("t", pid),
        "parent_id": None if pid == seed else pseudo("t", parent),
        # False when X did not return the parent (deleted, or past the crawl cap): the reply
        # still counts at its depth, but its branch does not join the tree.
        "parent_in_data": pid == seed or parent in ids,
        "hidden": post.get("resultType") == "hiddenReply",  # hidden by the seed post's author
        "depth": 0 if pid == seed else post.get("depth"),
        "created_at": iso(post.get("createdAt")),
        "lang": post.get("lang"),
        "text": clean_text(post.get("text") or ""),
        "likes": post.get("likeCount"),
        "replies": post.get("replyCount"),
        "retweets": post.get("retweetCount"),
        "quotes": post.get("quoteCount"),
        "views": post.get("viewCount"),
        "bookmarks": post.get("bookmarkCount"),
        "author_id": pseudo("u", author.get("id")),
        "author_followers": author.get("followers"),
        "author_following": author.get("following"),
        "author_posts": author.get("statusesCount"),
        "author_blue_verified": author.get("isBlueVerified"),
        "author_verified": author.get("verified") or author.get("isVerified"),
        "author_created_at": iso(author.get("createdAt")),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--topics", type=Path, default=TOPICS / "topics.json")
    parser.add_argument("--raw", type=Path, default=X / "xquik" / "raw")
    parser.add_argument("--out", type=Path, default=X / "clean" / "replies.jsonl")
    parser.add_argument("--per-user", type=int, default=3, help="most posts one account keeps in a topic's pool")
    args = parser.parse_args()

    topics = json.loads(args.topics.read_text(encoding="utf-8"))
    pseudo = Pseudonyms(X / "pseudonym_salt.txt")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    summary: dict[str, collections.Counter] = {}
    missing: list[str] = []
    with args.out.open("w", encoding="utf-8") as out:
        for t in topics:
            posts: dict[str, tuple[str, str, dict]] = {}  # tweet id -> (seed, ref, post); kept once
            for ref in t.get("ref", []):
                seed = STATUS_URL.search(ref).group(1)
                path = args.raw / f"{seed}.json"
                if not path.exists():
                    missing.append(ref)
                    continue
                for post in json.loads(path.read_text(encoding="utf-8")):
                    posts.setdefault(str(post["id"]), (seed, ref, post))
            seen_text: set[tuple] = set()
            per_user: collections.Counter = collections.Counter()
            counts = summary[t["topic"]] = collections.Counter()
            for pid in sorted(posts, key=int):  # oldest first, so the cap keeps each account's first replies
                seed, ref, post = posts[pid]
                row = {"seed_url": ref, **row_of(post, t["topic"], seed, pseudo, posts.keys())}
                key = (row["author_id"], re.sub(r"\W+", " ", row["text"].lower()).strip())
                if pid == seed:
                    reason = "root"
                elif row["lang"] != "en":
                    reason = "not_en"
                elif not LETTER.search(row["text"].replace("@user", "")):
                    reason = "no_text"
                elif key in seen_text:
                    reason = "repeat"
                elif per_user[row["author_id"]] >= args.per_user:
                    reason = "user_cap"
                else:
                    reason = None
                    seen_text.add(key)
                    per_user[row["author_id"]] += 1
                row["label_pool"] = reason is None
                row["drop_reason"] = reason
                out.write(json.dumps(row, ensure_ascii=False) + "\n")
                counts["posts"] += 1
                counts[reason or "pool"] += 1
                counts["orphans"] += not row["parent_in_data"]

    reasons = ["root", "not_en", "no_text", "repeat", "user_cap"]
    print(f"{'topic':45} {'posts':>6} {'pool':>6}  " + " ".join(f"{r:>8}" for r in reasons))
    total: collections.Counter = collections.Counter()
    for topic, c in summary.items():
        total.update(c)
        flag = "  < 1000" if c["pool"] < 1000 else ""
        print(f"{topic[:45]:45} {c['posts']:6} {c['pool']:6}  " + " ".join(f"{c[r]:8}" for r in reasons) + flag)
    print(f"{'TOTAL':45} {total['posts']:6} {total['pool']:6}  " + " ".join(f"{total[r]:8}" for r in reasons))
    print(f"{total['orphans']} replies whose parent X did not return (parent_in_data false)")
    if missing:
        print(f"no raw file for {len(missing)} refs (crawl them first): {missing}")
    print(f"wrote {args.out}")


if __name__ == "__main__":
    main()
