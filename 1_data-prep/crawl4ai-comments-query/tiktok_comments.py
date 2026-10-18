"""Collect TikTok comments with their reply structure from public video pages.

Opens each video in a persistent, user-logged-in Playwright browser profile,
scrolls the comment panel, expands "View replies", and records the JSON that
the page itself receives from TikTok's comment endpoints. Nothing is requested
outside what the page loads for a normal viewer.

It does not accept passwords, solve or bypass CAPTCHAs, or evade bot checks:
when TikTok shows a verification puzzle, the run pauses until a human solves
it in the visible browser window. Author names and handles are not stored.

Usage:
  python tiktok_comments.py --login                      # first time: log in manually
  python tiktok_comments.py --post-url URL [--post-url URL ...] --output out.jsonl
  python tiktok_comments.py --urls-file posts.txt --output out.jsonl
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_PROFILE = Path(__file__).resolve().parent / ".tiktok-profile"
DEFAULT_OUTPUT = Path(__file__).resolve().parent / "output" / "tiktok_comments.jsonl"
COMMENT_API = re.compile(r"/api/comment/list(?:/reply)?/")
MORE_REPLIES = re.compile(r"(view|see)\s+\d*\s*(more\s+)?repl|ดูการตอบกลับ|ดู\s*\d+\s*การตอบกลับ", re.IGNORECASE)
CAPTCHA_SELECTOR = '[id*="captcha"], [class*="captcha"]'


def parse_comment_payload(payload: dict[str, Any], post_url: str) -> list[dict[str, Any]]:
    """Map one comment-list response to de-identified rows with reply links.

    TikTok marks a reply with reply_id (its top-level comment) and
    reply_to_reply_id (the reply it answers, or "0" when it answers the top).
    """
    rows = []
    for item in payload.get("comments") or []:
        if not isinstance(item, dict) or not item.get("cid"):
            continue
        top = str(item.get("reply_id") or "0")
        nested = str(item.get("reply_to_reply_id") or "0")
        parent = nested if nested != "0" else top if top != "0" else None
        created = item.get("create_time")
        rows.append({
            "comment_id": str(item["cid"]),
            "parent_comment_id": parent,
            "platform": "TikTok",
            "post_url": post_url,
            "video_id": str(item.get("aweme_id") or ""),
            "text": str(item.get("text") or ""),
            "timestamp": datetime.fromtimestamp(int(created), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            if created else None,
            "likes_count": int(item.get("digg_count") or 0),
            "reply_count": int(item.get("reply_comment_total") or 0),
        })
    return rows


def wait_for_human_if_challenged(page: Any) -> None:
    challenge = page.locator(CAPTCHA_SELECTOR).first
    try:
        visible = challenge.is_visible()
    except Exception:
        visible = False
    if visible:
        input("Verification shown in the browser. Solve it there, then press Enter here to continue...")


def collect_video(page: Any, url: str, *, rounds: int, max_comments: int) -> list[dict[str, Any]]:
    collected: dict[str, dict[str, Any]] = {}

    def on_response(response: Any) -> None:
        if not COMMENT_API.search(response.url):
            return
        try:
            for row in parse_comment_payload(response.json(), url):
                collected.setdefault(row["comment_id"], row)
        except Exception:  # non-JSON or aborted responses are skipped
            pass

    page.on("response", on_response)
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=60_000)
        time.sleep(4)
        wait_for_human_if_challenged(page)
        for _ in range(rounds):
            for button in page.get_by_text(MORE_REPLIES).all():
                try:
                    if button.is_visible():
                        button.click(timeout=2_000)
                        time.sleep(0.6)
                except Exception:
                    pass
            page.mouse.wheel(0, 2_500)
            time.sleep(1.5)
            wait_for_human_if_challenged(page)
            if len(collected) >= max_comments:
                break
    finally:
        page.remove_listener("response", on_response)
    return list(collected.values())[:max_comments]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--post-url", action="append", default=[])
    parser.add_argument("--urls-file", type=Path)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--profile", type=Path, default=DEFAULT_PROFILE)
    parser.add_argument("--rounds", type=int, default=60, help="scroll/expand rounds per video")
    parser.add_argument("--max-comments", type=int, default=2000)
    parser.add_argument("--login", action="store_true", help="open the browser to log in, then exit")
    args = parser.parse_args()

    urls = list(args.post_url)
    if args.urls_file:
        urls += [line.strip() for line in args.urls_file.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not urls and not args.login:
        parser.error("give --post-url, --urls-file, or --login")

    from playwright.sync_api import sync_playwright

    args.output.parent.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as playwright:
        context = playwright.chromium.launch_persistent_context(str(args.profile), headless=False, locale="th-TH")
        page = context.pages[0] if context.pages else context.new_page()
        if args.login:
            page.goto("https://www.tiktok.com/login")
            input("Log in in the browser window, then press Enter here to save the profile...")
            context.close()
            return 0
        with args.output.open("a", encoding="utf-8") as sink:
            for url in urls:
                rows = collect_video(page, url, rounds=args.rounds, max_comments=args.max_comments)
                for row in rows:
                    sink.write(json.dumps(row, ensure_ascii=False) + "\n")
                replies = sum(1 for r in rows if r["parent_comment_id"])
                print(f"{url}: {len(rows)} comments, {replies} replies")
        context.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
