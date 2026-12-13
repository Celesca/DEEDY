import importlib.util
import sys
import unittest
from pathlib import Path

SPEC = importlib.util.spec_from_file_location("bluesky_crawl", Path(__file__).with_name("bluesky_crawl.py"))
crawl = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = crawl
SPEC.loader.exec_module(crawl)

PSEUDO = crawl.Pseudonymizer(b"test-salt")


def post(uri, did="did:plc:alice", text="hi", reply=None, embed=None, **counts):
    record = {"text": text, "createdAt": "2025-01-01T00:00:00Z", "langs": ["en"]}
    if reply:
        record["reply"] = {"parent": {"uri": reply[0]}, "root": {"uri": reply[1]}}
    if embed:
        record["embed"] = embed
    return {"uri": uri, "author": {"did": did, "handle": "alice.bsky.social"}, "record": record, **counts}


class NormalizeTests(unittest.TestCase):
    def test_reply_links_and_counts_are_pseudonymized(self):
        row = crawl.normalize_post(post("at://p/2", reply=("at://p/1", "at://p/0"), replyCount=3), "t", "thread", PSEUDO)
        self.assertEqual(row["post_id"], PSEUDO("at://p/2"))
        self.assertEqual(row["parent_id"], PSEUDO("at://p/1"))
        self.assertEqual(row["root_id"], PSEUDO("at://p/0"))
        self.assertEqual(row["reply_count"], 3)
        self.assertNotIn("did:plc:alice", str(row))
        self.assertNotIn("alice.bsky.social", str(row))

    def test_quote_with_media_points_at_the_quoted_post(self):
        embed = {"$type": "app.bsky.embed.recordWithMedia",
                 "record": {"record": {"uri": "at://p/9"}},
                 "media": {"$type": "app.bsky.embed.images"}}
        row = crawl.normalize_post(post("at://p/3", embed=embed), "t", "quote", PSEUDO)
        self.assertEqual(row["quote_of"], PSEUDO("at://p/9"))
        self.assertEqual(row["media"], "images")

    def test_root_post_has_no_parent(self):
        row = crawl.normalize_post(post("at://p/0"), "t", "search", PSEUDO)
        self.assertIsNone(row["parent_id"])
        self.assertIsNone(row["quote_of"])


class ThreadTests(unittest.TestCase):
    def test_flatten_walks_nested_replies_and_skips_missing_nodes(self):
        thread = {"post": post("at://p/0"), "replies": [
            {"post": post("at://p/1"), "replies": [{"post": post("at://p/2")}]},
            {"$type": "app.bsky.feed.defs#notFoundPost", "uri": "at://p/x"},
            {"post": post("at://p/1")},  # duplicate
        ]}
        uris = sorted(p["uri"] for p in crawl.flatten_thread(thread))
        self.assertEqual(uris, ["at://p/0", "at://p/1", "at://p/2"])


if __name__ == "__main__":
    unittest.main()
