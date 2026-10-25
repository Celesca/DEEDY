import importlib.util
import sys
import unittest
from pathlib import Path

MODULE_PATH = Path(__file__).resolve().parents[1] / "tiktok_comments.py"
SPEC = importlib.util.spec_from_file_location("tiktok_comments", MODULE_PATH)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


class TikTokCommentsTests(unittest.TestCase):
    def test_parses_top_level_and_nested_replies(self):
        payload = {
            "comments": [
                {"cid": "1", "text": "อร่อยมาก", "create_time": 1780000000, "digg_count": 5,
                 "reply_id": "0", "reply_to_reply_id": "0", "reply_comment_total": 2,
                 "aweme_id": "777", "user": {"nickname": "secret"}},
                {"cid": "2", "text": "จริง", "create_time": 1780000100, "digg_count": 1,
                 "reply_id": "1", "reply_to_reply_id": "0", "aweme_id": "777"},
                {"cid": "3", "text": "เห็นด้วย", "create_time": 1780000200, "digg_count": 0,
                 "reply_id": "1", "reply_to_reply_id": "2", "aweme_id": "777"},
            ]
        }
        rows = MODULE.parse_comment_payload(payload, "https://www.tiktok.com/@a/video/777")
        self.assertEqual([r["comment_id"] for r in rows], ["1", "2", "3"])
        self.assertEqual([r["parent_comment_id"] for r in rows], [None, "1", "2"])
        self.assertEqual(rows[0]["reply_count"], 2)
        self.assertEqual(rows[0]["timestamp"], "2026-05-28T20:26:40Z")
        self.assertNotIn("user", rows[0])
        self.assertTrue(all("secret" not in str(r) for r in rows))

    def test_reads_comments_from_har_export(self):
        import base64
        import json
        import tempfile

        top = {"comments": [{"cid": "1", "text": "a", "aweme_id": "999", "reply_id": "0"}]}
        reply = {"comments": [{"cid": "2", "text": "b", "aweme_id": "999", "reply_id": "1"},
                              {"cid": "1", "text": "a", "aweme_id": "999", "reply_id": "0"}]}
        har = {"log": {"entries": [
            {"request": {"url": "https://www.tiktok.com/api/comment/list/?aweme_id=999"},
             "response": {"content": {"text": json.dumps(top)}}},
            {"request": {"url": "https://www.tiktok.com/api/comment/list/reply/?item_id=999"},
             "response": {"content": {"encoding": "base64",
                                      "text": base64.b64encode(json.dumps(reply).encode()).decode()}}},
            {"request": {"url": "https://www.tiktok.com/api/item/detail/"},
             "response": {"content": {"text": "{}"}}},
        ]}}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "x.har"
            path.write_text(json.dumps(har), encoding="utf-8")
            rows = MODULE.rows_from_har(path)
        self.assertEqual(sorted(r["comment_id"] for r in rows), ["1", "2"])
        self.assertEqual({r["comment_id"]: r["parent_comment_id"] for r in rows}, {"1": None, "2": "1"})
        self.assertTrue(all(r["post_url"].endswith("999") for r in rows))

    def test_ignores_malformed_payload(self):
        self.assertEqual(MODULE.parse_comment_payload({"comments": None}, "u"), [])
        self.assertEqual(MODULE.parse_comment_payload({"comments": [{"text": "no id"}]}, "u"), [])


if __name__ == "__main__":
    unittest.main()
