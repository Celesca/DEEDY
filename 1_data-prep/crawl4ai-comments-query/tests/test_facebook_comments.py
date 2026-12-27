import base64
import importlib.util
import json
import re
import sys
import unittest
from pathlib import Path


MODULE_PATH = Path(__file__).resolve().parents[1] / "facebook_comments.py"
SPEC = importlib.util.spec_from_file_location("facebook_comments", MODULE_PATH)
assert SPEC and SPEC.loader
MODULE = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = MODULE
SPEC.loader.exec_module(MODULE)


class FacebookCommentsTests(unittest.TestCase):
    def test_detects_login_dialog_on_public_page_shell(self):
        page = """
        <html><head><title>Facebook</title></head><body>
          <form><input name="email"><input name="pass" type="password"></form>
        </body></html>
        """
        self.assertTrue(
            MODULE.is_authentication_page(
                "https://www.facebook.com/parameterthailand/posts/123", page
            )
        )

    def test_canonicalize_post_url(self):
        actual = MODULE.canonicalize_facebook_url(
            "https://m.facebook.com/example/posts/123/?fbclid=tracking"
        )
        self.assertEqual(actual, "https://www.facebook.com/example/posts/123")

    def test_canonicalize_accepts_percent_encoded_slug_and_photos_path(self):
        slug = "%E0%B8%A7%E0%B8%B4%E0%B9%88%E0%B8%87/1451301307031340/"
        for path in (f"page/posts/{slug}", f"page/photos/{slug}"):
            with self.subTest(path=path):
                actual = MODULE.canonicalize_facebook_url(f"https://www.facebook.com/{path}")
                self.assertEqual(actual, f"https://www.facebook.com/{path}".rstrip("/"))

    def test_extract_comments_resolves_reply_tree_from_aria_labels(self):
        def b64(comment_id):
            return base64.b64encode(f"comment:111_{comment_id}".encode()).decode()

        def item(dom_index, label, text, comment_id):
            return {
                "dom_index": dom_index, "dom_parent_index": -1, "aria_label": label,
                "raw_text": text, "author": "", "permalink": "", "parent_comment_id": "",
                "comment_id": b64(comment_id),
            }

        items = [
            {"dom_index": 0, "dom_parent_index": -1, "aria_label": "", "raw_text": "sidebar noise",
             "author": "", "permalink": "", "comment_id": "", "parent_comment_id": ""},
            item(1, "ความคิดเห็นจาก Ann Lee เมื่อ 3 สัปดาห์ที่แล้ว", "Ann Lee\nroot one", 101),
            item(2, "ข้อความตอบกลับจาก MK Restaurants ต่อความคิดเห็นของ Ann Lee เมื่อ 3 สัปดาห์ที่แล้ว",
                 "MK Restaurants\nthanks", 102),
            item(3, "Bob ตอบกลับการตอบกลับของ MK Restaurants 3 สัปดาห์ที่แล้ว", "Bob\nnice", 103),
            item(4, "ความคิดเห็นจาก Cy เมื่อ 2 สัปดาห์ที่แล้ว", "Cy\nsame text", 104),
            item(5, "ความคิดเห็นจาก Dee เมื่อ 2 สัปดาห์ที่แล้ว", "Dee\nsame text", 105),
        ]
        page = (
            '<html><body><script id="deedy-facebook-payload" type="application/json">'
            + json.dumps({"post_text": "post", "comments": items}) + "</script></body></html>"
        )
        _, comments = MODULE.extract_comments(page, 50)
        by_id = {c.comment_id: c for c in comments}
        self.assertEqual(len(comments), 5, "sidebar article dropped, equal texts kept")
        self.assertIsNone(by_id["101"].parent_comment_id)
        self.assertEqual((by_id["102"].parent_comment_id, by_id["102"].depth), ("101", 1))
        self.assertEqual((by_id["103"].parent_comment_id, by_id["103"].depth), ("102", 2))
        self.assertIsNone(by_id["104"].parent_comment_id)
        self.assertEqual(by_id["105"].depth, 0)

    def test_expansion_label_loads_comments_but_never_opens_reactions(self):
        pattern = re.compile(MODULE.EXPANSION_LABEL, re.IGNORECASE)
        for label in ("ดูการตอบกลับ 7 รายการ", "ดูความคิดเห็นเพิ่มเติม", "ดูความคิดเห็นที่ถูกซ่อน",
                      "ความคิดเห็น 12 รายการ", "View 3 replies", "View more comments", "12 comments"):
            self.assertRegex(label, pattern)
        for label in ("60 คนแสดงความรู้สึก ดูว่าใครบ้างที่แสดงความรู้สึกต่อความคิดเห็นนี้",
                      "1 คนแสดงความรู้สึก ดูว่าใครแสดงความรู้สึกต่อความคิดเห็น",
                      "60 reactions; see who reacted to this comment", "ตอบกลับ", "โหวตลดอันดับความคิดเห็น"):
            self.assertNotRegex(label, pattern)

    def test_clean_comment_moves_date_and_badge_out_of_the_text(self):
        comment = MODULE.clean_comment(
            "SNFX\n\xa0\n·\nวันเสาร์ที่ 19 ธันวาคม 2026 เวลา 02:24 น.\n1 สัปดาห์\n\xa0\n·\n"
            "ผู้เขียน\nplot hole มันเยอะ\nตอบกลับ", explicit_author="SNFX")
        self.assertEqual(comment.text, "plot hole มันเยอะ")
        self.assertEqual(comment.commented_at, "2026-12-19T02:24:00+07:00")

    def test_canonicalize_story_url_keeps_identifiers(self):
        actual = MODULE.canonicalize_facebook_url(
            "https://www.facebook.com/story.php?story_fbid=99&id=42&fbclid=x"
        )
        self.assertEqual(
            actual,
            "https://www.facebook.com/story.php?story_fbid=99&id=42",
        )

    def test_rejects_non_facebook_or_non_post_url(self):
        self.assertIsNone(MODULE.canonicalize_facebook_url("https://example.com/posts/1"))
        self.assertIsNone(MODULE.canonicalize_facebook_url("https://facebook.com/login"))

    def test_discover_post_urls_deduplicates(self):
        page = """
        <a href="/page/posts/123?fbclid=a">one</a>
        <a href="https://m.facebook.com/page/posts/123">duplicate</a>
        <a href="https://example.com/news">external</a>
        <a href="/story.php?story_fbid=9&id=8">two</a>
        """
        self.assertEqual(
            MODULE.discover_post_urls(page, 10),
            [
                "https://www.facebook.com/page/posts/123",
                "https://www.facebook.com/story.php?story_fbid=9&id=8",
            ],
        )

    def test_extract_comments_from_injected_payload(self):
        payload = {
            "post_text": "ข่าวตัวอย่าง",
            "comments": [
                {
                    "raw_text": "สมชาย\nเห็นด้วยครับ\nถูกใจ\nตอบกลับ\n2 ชม.",
                    "author": "สมชาย",
                    "permalink": "https://facebook.com/page/posts/123?fbclid=x",
                },
                {
                    "raw_text": "สมชาย\nเห็นด้วยครับ\nถูกใจ",
                    "author": "สมชาย",
                    "permalink": "",
                },
            ],
        }
        encoded = json.dumps(payload, ensure_ascii=False).replace("<", "\\u003c")
        page = f'<script id="deedy-facebook-payload" type="application/json">{encoded}</script>'
        post_text, comments = MODULE.extract_comments(page, 100)
        self.assertEqual(post_text, "ข่าวตัวอย่าง")
        self.assertEqual(len(comments), 1)
        self.assertEqual(comments[0].text, "เห็นด้วยครับ")
        self.assertEqual(comments[0].author, "สมชาย")

    def test_extract_comments_keeps_reply_structure(self):
        payload = {
            "post_text": "",
            "comments": [
                {"raw_text": "เอ\nอร่อยมาก", "author": "เอ", "permalink": "",
                 "comment_id": "100", "parent_comment_id": "", "dom_index": 0, "dom_parent_index": -1},
                {"raw_text": "บี\nจริงครับ", "author": "บี", "permalink": "",
                 "comment_id": "101", "parent_comment_id": "100", "dom_index": 1, "dom_parent_index": 0},
                {"raw_text": "ซี\nเห็นด้วย", "author": "ซี", "permalink": "",
                 "comment_id": "", "parent_comment_id": "", "dom_index": 2, "dom_parent_index": 1},
            ],
        }
        encoded = json.dumps(payload, ensure_ascii=False).replace("<", "\\u003c")
        page = f'<script id="deedy-facebook-payload" type="application/json">{encoded}</script>'
        _, comments = MODULE.extract_comments(page, 100)
        self.assertEqual([c.comment_id for c in comments], ["100", "101", "dom:2"])
        self.assertEqual([c.parent_comment_id for c in comments], [None, "100", "101"])
        self.assertEqual([c.depth for c in comments], [0, 1, 2])


if __name__ == "__main__":
    unittest.main()
