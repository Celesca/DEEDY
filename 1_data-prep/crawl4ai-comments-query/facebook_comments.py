#!/usr/bin/env python3
"""Query public Facebook posts and collect visible comments with Crawl4AI.

The crawler reuses a browser profile created by the user with Crawl4AI's
profile manager. It does not accept Facebook passwords or raw cookie values,
and it does not attempt to solve checkpoints or CAPTCHAs.
"""

from __future__ import annotations

import argparse
import asyncio
import base64
import hashlib
import html
import json
import re
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Iterable
from urllib.parse import parse_qsl, quote_plus, urlencode, urljoin, urlsplit, urlunsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from paths import FACEBOOK  # noqa: E402

FACEBOOK_ORIGIN = "https://www.facebook.com"
DEFAULT_OUTPUT = FACEBOOK / "facebook_comments.jsonl"

POST_PATH_PATTERNS = (
    re.compile(r"/[^/?#]+/posts/[^/?#]+", re.IGNORECASE),
    re.compile(r"/groups/[^/?#]+/posts/[^/?#]+", re.IGNORECASE),
    re.compile(r"/permalink\.php", re.IGNORECASE),
    re.compile(r"/story\.php", re.IGNORECASE),
    re.compile(r"/photos?(?:\.php|/)", re.IGNORECASE),
    re.compile(r"/(?:watch|videos|reel)/", re.IGNORECASE),
)

UI_ONLY_LINES = {
    "like",
    "reply",
    "share",
    "edited",
    "see translation",
    "view more replies",
    "ถูกใจ",
    "ตอบกลับ",
    "แชร์",
    "แก้ไขแล้ว",
    "ดูคำแปล",
    "ดูการตอบกลับเพิ่มเติม",
}

TIME_LINE = re.compile(
    r"^(?:\d+\s*(?:s|m|h|d|w|y|sec|min|hr|day|week|year)s?|"
    r"\d+\s*(?:วินาที|นาที|ชม\.?|ชั่วโมง|วัน|สัปดาห์|เดือน|ปี)|"
    r"just now|เมื่อสักครู่)$",
    re.IGNORECASE,
)


# The full post date Facebook puts above a comment's text (Thai locale).
DATE_LINE = re.compile(
    r"^วัน\S+?ที่\s+(?P<day>\d{1,2})\s+(?P<month>\S+)\s+(?P<year>\d{4})\s+เวลา\s+"
    r"(?P<hour>\d{1,2}):(?P<minute>\d{2})\s*น\.$"
)
THAI_MONTHS = (
    "มกราคม", "กุมภาพันธ์", "มีนาคม", "เมษายน", "พฤษภาคม", "มิถุนายน",
    "กรกฎาคม", "สิงหาคม", "กันยายน", "ตุลาคม", "พฤศจิกายน", "ธันวาคม",
)
# Labels Facebook shows between that date and the text.
AUTHOR_BADGES = {"ผู้เขียน", "โดยผู้เขียน", "แฟนตัวยง", "author", "top fan"}
FOLLOW_BUTTON = {"ติดตาม", "follow"}  # also a plausible one-word comment

# Buttons that load more comments or replies. "60 คนแสดงความรู้สึก ดูว่าใครบ้าง...
# ต่อความคิดเห็นนี้" also mentions comments, but opens a reactions dialog that
# blocks further loading. Used by both Python and the page's JavaScript.
EXPANSION_LABEL = (
    r"^(?![\s\S]*(?:แสดงความรู้สึก|\breact))[\s\S]*?(?:"
    r"(?:view|see|load|more|previous).*?(?:comment|repl)"
    r"|(?:ดู|โหลด).*?(?:ความคิดเห็น|ความเห็น|การตอบกลับ)|ความคิดเห็นก่อนหน้า"
    r"|^\s*\d[\d,.]*\s*(?:comments?|replies)\s*$"
    r"|^\s*(?:ความคิดเห็น|ความเห็น|การตอบกลับ)\s*\d[\d,.]*\s*(?:รายการ)?\s*$)"
)


# Marks the page's console messages that report [comments loaded, total shown].
PROGRESS_PREFIX = "deedy-progress:"


@dataclass(frozen=True)
class ExtractedComment:
    text: str
    raw_text: str
    author: str | None
    permalink: str | None
    comment_id: str | None = None
    parent_comment_id: str | None = None
    depth: int = 0
    commented_at: str | None = None


class FacebookPageParser(HTMLParser):
    """Collect links, the title, and the injected JSON payload from a page."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.links: list[str] = []
        self.title_parts: list[str] = []
        self.payload_parts: list[str] = []
        self._in_title = False
        self._in_payload = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if tag == "a" and attributes.get("href"):
            self.links.append(str(attributes["href"]))
        elif tag == "title":
            self._in_title = True
        elif tag == "script" and attributes.get("id") == "deedy-facebook-payload":
            self._in_payload = True

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self._in_title = False
        elif tag == "script" and self._in_payload:
            self._in_payload = False

    def handle_data(self, data: str) -> None:
        if self._in_title:
            self.title_parts.append(data)
        if self._in_payload:
            self.payload_parts.append(data)

    @property
    def title(self) -> str:
        return " ".join(part.strip() for part in self.title_parts if part.strip())

    @property
    def payload(self) -> str:
        return "".join(self.payload_parts).strip()


def parse_page(page_html: str) -> FacebookPageParser:
    parser = FacebookPageParser()
    parser.feed(page_html or "")
    parser.close()
    return parser


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def canonicalize_facebook_url(raw_url: str) -> str | None:
    """Return a stable Facebook post URL, or None for non-post links."""
    if not raw_url:
        return None

    raw_url = html.unescape(raw_url.strip())
    absolute = urljoin(FACEBOOK_ORIGIN, raw_url)
    parts = urlsplit(absolute)
    host = parts.netloc.lower().split(":", 1)[0]
    if host not in {"facebook.com", "www.facebook.com", "m.facebook.com"}:
        return None
    if parts.path.startswith(("/login", "/checkpoint", "/l.php")):
        return None
    if not any(pattern.search(parts.path) for pattern in POST_PATH_PATTERNS):
        return None

    kept_query: list[tuple[str, str]] = []
    allowed_keys = {"story_fbid", "id", "fbid", "v", "set"}
    for key, value in parse_qsl(parts.query, keep_blank_values=False):
        if key in allowed_keys:
            kept_query.append((key, value))

    path = re.sub(r"/{2,}", "/", parts.path).rstrip("/") or "/"
    return urlunsplit(("https", "www.facebook.com", path, urlencode(kept_query), ""))


def discover_post_urls(page_html: str, limit: int) -> list[str]:
    """Discover unique post permalinks from a rendered Facebook search page."""
    if limit <= 0:
        return []
    page = parse_page(page_html)
    discovered: list[str] = []
    seen: set[str] = set()
    for href in page.links:
        normalized = canonicalize_facebook_url(href)
        if normalized and normalized not in seen:
            seen.add(normalized)
            discovered.append(normalized)
            if len(discovered) >= limit:
                break
    return discovered


def _clean_lines(raw_text: str) -> list[str]:
    lines: list[str] = []
    for raw_line in raw_text.replace("\u200b", "").splitlines():
        line = re.sub(r"\s+", " ", raw_line).strip()
        if not line:
            continue
        lowered = line.casefold()
        if lowered in UI_ONLY_LINES or TIME_LINE.fullmatch(line):
            continue
        if re.fullmatch(r"[·•]\s*", line):
            continue
        lines.append(line)
    return lines


def parse_date_line(line: str) -> str | None:
    """Turn Facebook's Thai date line into an ISO timestamp (Bangkok time)."""
    match = DATE_LINE.match(line)
    if not match or match["month"] not in THAI_MONTHS:
        return None
    month = THAI_MONTHS.index(match["month"]) + 1
    return (
        f"{match['year']}-{month:02d}-{int(match['day']):02d}"
        f"T{int(match['hour']):02d}:{match['minute']}:00+07:00"
    )


def clean_comment(raw_text: str, explicit_author: str | None = None) -> ExtractedComment | None:
    """Remove common Facebook action/time labels from an accessible text block."""
    lines = _clean_lines(raw_text)
    if not lines:
        return None

    author = re.sub(r"\s+", " ", explicit_author or "").strip() or None
    if author and lines and lines[0].casefold() == author.casefold():
        lines = lines[1:]
    elif not author and len(lines) >= 2 and len(lines[0]) <= 80:
        # Facebook's accessible comment block normally starts with the author.
        author = lines.pop(0)

    commented_at = parse_date_line(lines[0]) if lines else None
    if commented_at:
        lines = lines[1:]
        while lines and (lines[0].casefold() in AUTHOR_BADGES
                         or len(lines) > 1 and lines[0].casefold() in FOLLOW_BUTTON):
            lines = lines[1:]

    text = "\n".join(lines).strip()
    if not text or text.casefold() in UI_ONLY_LINES:
        return None
    return ExtractedComment(text=text, raw_text=raw_text.strip(), author=author, permalink=None,
                            commented_at=commented_at)


COMMENT_LABEL = re.compile(r"^(?:ความคิดเห็นจาก)\s+(?P<author>.+?)(?:\s+เมื่อ\s.*)?$")
REPLY_LABEL = re.compile(
    r"^ข้อความตอบกลับจาก\s+(?P<author>.+?)\s+ต่อความคิดเห็นของ\s+(?P<target>.+)$"
)
REPLY_TO_REPLY_LABEL = re.compile(
    r"^(?P<author>.+?)\s+ตอบกลับการตอบกลับของ\s+(?P<target>.+)$"
)


def parse_comment_label(label: str) -> tuple[str, str, str] | None:
    """Classify a comment article's aria-label as (kind, author, target text).

    Facebook renders a thread as flat sibling articles, so the label is the only
    place that says who replied to whom: "ความคิดเห็นจาก A" is a top-level comment,
    "ข้อความตอบกลับจาก A ต่อความคิดเห็นของ B" a reply to B's comment, and
    "A ตอบกลับการตอบกลับของ B" a reply to B's reply (target still carries the time).
    """
    label = re.sub(r"\s+", " ", label or "").strip()
    for kind, pattern in (("reply", REPLY_LABEL), ("reply_to_reply", REPLY_TO_REPLY_LABEL),
                          ("top", COMMENT_LABEL)):
        match = pattern.match(label)
        if match:
            return kind, match["author"].strip(), (match.groupdict().get("target") or "").strip()
    return None


def normalize_comment_id(raw_id: object) -> str | None:
    """Facebook link ids are either numeric or base64 of "comment:<post>_<id>"."""
    value = str(raw_id or "").strip()
    if not value or value.isdigit():
        return value or None
    try:
        decoded = base64.b64decode(value + "=" * (-len(value) % 4), validate=True).decode("utf-8")
    except (ValueError, UnicodeDecodeError):
        return value
    return decoded.rsplit("_", 1)[-1] if decoded.startswith("comment:") else value


def _resolve_label_parents(items: list[dict[str, Any]], ids: dict[Any, str]) -> dict[Any, str | None]:
    """Map dom_index -> parent id using each article's label, in document order."""
    parents: dict[Any, str | None] = {}
    thread_root: str | None = None
    latest_by_author: dict[str, str] = {}
    for item in items:
        dom, cid = item.get("dom_index"), ids[item.get("dom_index")]
        parsed = parse_comment_label(str(item.get("aria_label") or ""))
        if parsed is None:
            continue
        kind, author, target = parsed
        if kind == "top":
            thread_root, latest_by_author = cid, {}
            parents[dom] = None
        elif kind == "reply":
            parents[dom] = thread_root
        else:
            # Longest known author name that starts the target text wins.
            names = [n for n in latest_by_author if target == n or target.startswith(n + " ")]
            best = max(names, key=len) if names else None
            parents[dom] = latest_by_author[best] if best else thread_root
        latest_by_author[author] = cid
    return parents


def extract_comments(page_html: str, max_comments: int) -> tuple[str | None, list[ExtractedComment]]:
    """Read the JSON payload injected by the Crawl4AI interaction script."""
    encoded_payload = parse_page(page_html).payload
    if not encoded_payload:
        return None, []

    try:
        payload = json.loads(encoded_payload)
    except (TypeError, json.JSONDecodeError):
        return None, []

    post_text = payload.get("post_text") or None
    if max_comments <= 0:
        return post_text, []
    items = [item for item in payload.get("comments", []) if isinstance(item, dict)]
    # Keep only real comment articles when labels identify them; this drops the
    # sidebar/notification articles that share role="article".
    labelled = [i for i in items if parse_comment_label(str(i.get("aria_label") or ""))]
    items = labelled or items

    # Reply structure, strongest signal first: an explicit parent id from a
    # reply link, then the label ("A replied to B"), then DOM nesting.
    ids_by_dom = {
        item.get("dom_index"): normalize_comment_id(item.get("comment_id")) or f"dom:{item.get('dom_index')}"
        for item in items
    }
    label_parent = _resolve_label_parents(items, ids_by_dom) if labelled else {}
    parent_by_dom: dict[Any, str | None] = {}
    for item in items:
        dom = item.get("dom_index")
        parent_by_dom[dom] = (
            normalize_comment_id(item.get("parent_comment_id"))
            or label_parent.get(dom)
            or ids_by_dom.get(item.get("dom_parent_index"))
        )
    parent_of_id = {ids_by_dom[d]: p for d, p in parent_by_dom.items()}

    parsed_by_dom: dict[Any, ExtractedComment | None] = {}
    for item in items:
        parsed_by_dom[item.get("dom_index")] = clean_comment(
            str(item.get("raw_text") or ""),
            explicit_author=str(item.get("author") or "") or None,
        )

    def kept_parent(parent_id: str | None) -> str | None:
        # A parent without text (sticker/photo only) is skipped; attach to its parent.
        dropped = {ids_by_dom[d] for d, c in parsed_by_dom.items() if c is None}
        for _ in range(50):
            if parent_id not in dropped:
                return parent_id
            parent_id = parent_of_id.get(parent_id)
        return None

    comments: list[ExtractedComment] = []
    seen: set[str] = set()
    for item in items:
        dom_index = item.get("dom_index")
        parsed = parsed_by_dom[dom_index]
        comment_id = ids_by_dom[dom_index]
        if parsed is None or comment_id in seen:
            continue
        seen.add(comment_id)
        parent_id = kept_parent(parent_by_dom[dom_index])
        depth, cursor = 0, parent_id
        while cursor and depth < 50:
            depth += 1
            cursor = kept_parent(parent_of_id.get(cursor))
        comments.append(
            ExtractedComment(
                text=parsed.text,
                raw_text=parsed.raw_text,
                author=parsed.author,
                permalink=canonicalize_facebook_url(str(item.get("permalink") or "")),
                comment_id=comment_id,
                parent_comment_id=parent_id,
                depth=depth,
                commented_at=parsed.commented_at,
            )
        )
        if len(comments) >= max_comments:
            break
    return post_text, comments


def declared_comment_count(page_html: str) -> int:
    """The total Facebook displays on the post, or 0 when it is not shown."""
    try:
        diagnostics = json.loads(parse_page(page_html).payload or "{}").get("diagnostics", {})
        return int(diagnostics.get("declared_comment_count") or 0)
    except (AttributeError, TypeError, ValueError):
        return 0


def make_interaction_script(scroll_rounds: int, click_rounds: int, stop_at: int = 0) -> str:
    """Build JavaScript that loads the full comment thread and serializes the DOM.

    Facebook opens a post in a modal dialog whose comment list scrolls on its own,
    so the loop scrolls that container (not the window), switches the sort to "All
    comments", and keeps clicking "view N replies" / "view more comments" until the
    comment count stops growing. Selectors use accessible roles and labels rather
    than generated class names; Facebook changes its DOM frequently, so the payload
    stays simple and auditable.
    """
    rounds = max(int(scroll_rounds), int(click_rounds))
    return rf"""
return await (async () => {{
  const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));
  const visible = (node) => {{
    const rect = node.getBoundingClientRect();
    const style = window.getComputedStyle(node);
    return rect.width > 0 && rect.height > 0 && style.visibility !== 'hidden';
  }};
  const labelOf = (node) => (node.innerText || node.getAttribute('aria-label') || '').trim();
  const expansionPattern = new RegExp({json.dumps(EXPANSION_LABEL)}, 'i');
  const moreTextPattern = /^(?:see more|more|ดูเพิ่มเติม|เพิ่มเติม)$/i;
  const sortPattern = /^(?:เกี่ยวข้องมากที่สุด|ใหม่ล่าสุด|most relevant|newest|top comments)$/i;
  const allCommentsPattern = /^(?:ความคิดเห็นทั้งหมด|all comments)/i;
  const commentArticles = () => document.querySelectorAll('[role="article"][aria-label]');

  // The comment list lives in the tallest scrollable element that holds comment
  // articles, preferring one inside a dialog; fall back to the page itself.
  const findScroller = () => {{
    const found = [...document.querySelectorAll('div')].filter((node) =>
      /(auto|scroll)/.test(window.getComputedStyle(node).overflowY) &&
      node.scrollHeight > node.clientHeight + 100 && node.clientHeight > 250 &&
      visible(node) && node.querySelector('[role="article"][aria-label]'));
    const inDialog = found.filter((node) => node.closest('[role="dialog"]'));
    const pool = inDialog.length ? inDialog : found;
    pool.sort((a, b) => b.scrollHeight - a.scrollHeight);
    return pool[0] || document.scrollingElement;
  }};

  for (let wait = 0; wait < 20 && !commentArticles().length; wait += 1) await sleep(500);

  // Reels start with the comment panel closed. The action column lists numeric
  // buttons top to bottom: reactions, comments, shares. Open the comments one.
  if (!commentArticles().length && /\/reel\//.test(location.pathname)) {{
    const counts = [...document.querySelectorAll('[role="button"]')]
      .filter((node) => visible(node) && /^[\d.,]+\s*(?:พัน|หมื่น|แสน|ล้าน|[KkMm])?$/.test(labelOf(node)))
      .sort((a, b) => a.getBoundingClientRect().top - b.getBoundingClientRect().top);
    if (counts.length >= 2) counts[1].click();
    for (let wait = 0; wait < 20 && !commentArticles().length; wait += 1) await sleep(500);
  }}

  try {{
    const sortButton = [...document.querySelectorAll('[role="button"]')]
      .find((node) => visible(node) && sortPattern.test(labelOf(node)));
    if (sortButton) {{
      sortButton.scrollIntoView({{ block: 'center' }});
      sortButton.click();
      await sleep(1200);
      const choice = [...document.querySelectorAll('[role="menu"] *, [role="menuitem"], [role="menuitemradio"], [role="option"]')]
        .find((node) => visible(node) && allCommentsPattern.test(labelOf(node).split('\n')[0].trim()));
      if (choice) {{ choice.click(); await sleep(3000); }}
    }}
  }} catch (_) {{}}

  // Facebook's own total, e.g. "แสดงความคิดเห็นต่อโพสต์ของ X, 1,593 ความคิดเห็น".
  const declaredCount = () => {{
    const list = findScroller();
    const root = list.closest('[role="dialog"]') || document;
    for (const node of root.querySelectorAll('[role="button"][aria-label]')) {{
      const match = node.getAttribute('aria-label').match(/,\s*([\d,]+)\s*(?:ความคิดเห็น|comments?)\s*$/i);
      if (match) return Number(match[1].replace(/,/g, ''));
    }}
    return 0;
  }};
  const declared = declaredCount();

  const stopAt = {int(stop_at)};
  let last = -1;
  let stable = 0;
  for (let round = 0; round < {rounds}; round += 1) {{
    const scroller = findScroller();
    const onPage = scroller === document.scrollingElement;
    const scope = onPage ? document : scroller;
    const controls = [...scope.querySelectorAll('[role="button"], button')]
      .filter((node) => visible(node) && expansionPattern.test(labelOf(node)))
      .slice(0, 25);
    for (const control of controls) {{
      try {{ control.scrollIntoView({{ block: 'center' }}); control.click(); await sleep(400); }} catch (_) {{}}
    }}
    if (onPage) window.scrollBy(0, Math.max(window.innerHeight * 0.85, 700));
    else scroller.scrollTop = scroller.scrollHeight;
    await sleep(1300);
    const count = scope.querySelectorAll('[role="article"][aria-label]').length;
    console.log('{PROGRESS_PREFIX}' + JSON.stringify([count, declared]));
    if (stopAt && count >= stopAt) break;
    stable = count === last ? stable + 1 : 0;
    // Below Facebook's total the page may just be slow, so wait longer.
    if (stable >= (declared && count < declared ? 10 : 4)) break;
    last = count;
  }}

  const moreScope = findScroller();
  for (const control of [...(moreScope === document.scrollingElement ? document : moreScope).querySelectorAll('[role="button"], button')]) {{
    if (visible(control) && moreTextPattern.test(labelOf(control))) {{
      try {{ control.click(); }} catch (_) {{}}
    }}
  }}
  await sleep(500);

  const postMessage = document.querySelector('[data-ad-preview="message"], [data-ad-comet-preview="message"]');
  const comments = [];
  const articles = [...document.querySelectorAll('[role="article"]')];
  const commentIds = (article) => {{
    // A reply link may carry reply_comment_id (self) and comment_id (parent);
    // otherwise comment_id is the comment's own (base64) id. Skip links inside
    // nested replies.
    for (const link of article.querySelectorAll('a[href*="comment_id="]')) {{
      if (link.closest('[role="article"]') !== article) continue;
      try {{
        const params = new URL(link.href, location.href).searchParams;
        const reply = params.get('reply_comment_id');
        const top = params.get('comment_id');
        if (reply) return {{ id: reply, parent: top || '' }};
        if (top) return {{ id: top, parent: '' }};
      }} catch (_) {{}}
    }}
    return {{ id: '', parent: '' }};
  }};
  for (const [domIndex, article] of articles.entries()) {{
    if (article === postMessage || article.contains(postMessage)) continue;
    // innerText of a comment includes its nested replies; strip them.
    let rawText = (article.innerText || '').trim();
    for (const nested of article.querySelectorAll('[role="article"]')) {{
      const nestedText = (nested.innerText || '').trim();
      if (nestedText) rawText = rawText.replace(nestedText, '').trim();
    }}
    if (!rawText) continue;
    const parentArticle = article.parentElement && article.parentElement.closest('[role="article"]');
    const profileLink = article.querySelector('a[role="link"] strong, a[role="link"] span');
    const permalinkNode = [...article.querySelectorAll('a[href]')].find((a) =>
      /\/posts\/|story_fbid=|\/permalink\.php|\/photo|\/videos\/|\/reel\//i.test(a.getAttribute('href') || '')
    );
    const ids = commentIds(article);
    comments.push({{
      raw_text: rawText,
      aria_label: article.getAttribute('aria-label') || '',
      author: profileLink ? (profileLink.innerText || '').trim() : '',
      permalink: permalinkNode ? permalinkNode.href : '',
      comment_id: ids.id,
      parent_comment_id: ids.parent,
      dom_index: domIndex,
      dom_parent_index: parentArticle ? articles.indexOf(parentArticle) : -1
    }});
  }}

  const payload = {{
    page_url: location.href,
    title: document.title,
    post_text: postMessage ? (postMessage.innerText || '').trim() : '',
    comments,
    diagnostics: {{
      declared_comment_count: declared,
      article_count: articles.length,
      comment_article_count: commentArticles().length,
      comment_permalink_count: document.querySelectorAll('a[href*="comment_id="], a[href*="reply_comment_id="]').length,
      dialog_count: document.querySelectorAll('[role="dialog"]').length,
      login_form_count: document.querySelectorAll('form[action*="login"], input[name="email"]').length
    }}
  }};
  document.querySelector('#deedy-facebook-payload')?.remove();
  const payloadNode = document.createElement('script');
  payloadNode.id = 'deedy-facebook-payload';
  payloadNode.type = 'application/json';
  payloadNode.textContent = JSON.stringify(payload).replace(/</g, '<');
  document.body.appendChild(payloadNode);
}})();
"""


def is_authentication_page(url: str, page_html: str) -> bool:
    parts = urlsplit(url or "")
    if parts.path.startswith(("/login", "/checkpoint", "/recover")):
        return True
    title = parse_page(page_html).title.casefold()
    if title in {"log in to facebook", "เข้าสู่ระบบ facebook"}:
        return True
    # Facebook can show a public-page shell with a login dialog while keeping
    # the requested URL and a generic title. Detect stable login form fields.
    return bool(
        re.search(r'<input\b[^>]*\bname=["\']email["\']', page_html, re.IGNORECASE)
        and re.search(r'<input\b[^>]*\bname=["\']pass["\']', page_html, re.IGNORECASE)
    )


def record_id(post_url: str, comment_text: str, comment_id: str | None = None) -> str:
    # A real Facebook comment id keeps identical texts ("555") as separate nodes;
    # DOM-position ids are not stable across runs, so those fall back to the text.
    stable_id = comment_id if comment_id and not comment_id.startswith("dom:") else ""
    payload = f"{post_url}\0{stable_id or re.sub(r'\s+', ' ', comment_text).strip()}"
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:24]


def load_seen_ids(path: Path) -> set[str]:
    seen: set[str] = set()
    if not path.exists():
        return seen
    with path.open("r", encoding="utf-8") as handle:
        for line in handle:
            try:
                value = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(value, dict) and value.get("id"):
                seen.add(str(value["id"]))
    return seen


def append_jsonl(path: Path, records: Iterable[dict[str, Any]]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    written = 0
    with path.open("a", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
            written += 1
        handle.flush()
    return written


async def open_crawler(profile: Path, headless: bool, verbose: bool):
    try:
        from crawl4ai import AsyncWebCrawler, BrowserConfig
    except ImportError as exc:
        raise RuntimeError(
            "Crawl4AI is not installed. Run: pip install -r requirements.txt && crawl4ai-setup"
        ) from exc

    config = BrowserConfig(
        browser_type="chromium",
        headless=headless,
        use_managed_browser=True,
        use_persistent_context=True,
        user_data_dir=str(profile),
        viewport_width=1440,
        viewport_height=1200,
        verbose=verbose,
        extra_args=["--disable-notifications"],
    )
    return AsyncWebCrawler(config=config)


def track_progress(crawler: Any, bar: Any, max_comments: int) -> None:
    """Move a tqdm bar as the page reports how many comments it has loaded."""

    def on_console(message: Any) -> None:
        if not message.text.startswith(PROGRESS_PREFIX):
            return
        count, declared = json.loads(message.text[len(PROGRESS_PREFIX):])
        bar.total = min(declared, max_comments) if declared else None
        bar.n = min(count, max_comments)
        bar.refresh()

    async def watch_page(page: Any, **_: Any) -> Any:
        page.on("console", on_console)
        return page

    crawler.crawler_strategy.set_hook("on_page_context_created", watch_page)


async def crawl_page(
    crawler: Any,
    url: str,
    *,
    locale: str,
    scroll_rounds: int,
    click_rounds: int,
    verbose: bool,
    max_comments: int = 0,
) -> Any:
    from crawl4ai import CacheMode, CrawlerRunConfig

    config = CrawlerRunConfig(
        cache_mode=CacheMode.BYPASS,
        word_count_threshold=1,
        wait_until="domcontentloaded",
        page_timeout=90_000 + max(scroll_rounds, click_rounds) * 12_000,
        delay_before_return_html=2.0,
        locale=locale,
        timezone_id="Asia/Bangkok",
        js_code=make_interaction_script(
            scroll_rounds, click_rounds, stop_at=max_comments + 25 if max_comments else 0
        ),
        verbose=verbose,
    )
    return await crawler.arun(url=url, config=config)


async def check_auth(args: argparse.Namespace) -> int:
    crawler = await open_crawler(args.profile, args.headless, args.verbose)
    async with crawler:
        result = await crawl_page(
            crawler,
            f"{FACEBOOK_ORIGIN}/me",
            locale=args.locale,
            scroll_rounds=0,
            click_rounds=0,
            verbose=args.verbose,
        )
    final_url = str(getattr(result, "url", "") or "")
    page_html = str(getattr(result, "html", "") or "")
    if not getattr(result, "success", False) or is_authentication_page(final_url, page_html):
        print("Facebook authentication is not available in this profile.", file=sys.stderr)
        return 2
    print(f"Authentication profile is usable: {args.profile}")
    return 0


async def collect_post(
    crawler: Any,
    post_url: str,
    *,
    query: str | None,
    args: argparse.Namespace,
    seen_ids: set[str],
) -> tuple[int, int]:
    result = await crawl_page(
        crawler,
        post_url,
        locale=args.locale,
        scroll_rounds=args.scroll_rounds,
        click_rounds=args.click_rounds,
        verbose=args.verbose,
        max_comments=args.max_comments,
    )
    final_url = str(getattr(result, "url", "") or post_url)
    page_html = str(getattr(result, "html", "") or "")
    if not getattr(result, "success", False):
        message = str(getattr(result, "error_message", "crawl failed") or "crawl failed")
        raise RuntimeError(f"Failed to crawl {post_url}: {message}")
    if is_authentication_page(final_url, page_html):
        raise RuntimeError(
            "Facebook redirected to login/checkpoint. Recreate or refresh the Crawl4AI profile."
        )

    if args.verbose:
        parsed_page = parse_page(page_html)
        payload_count = 0
        diagnostics: dict[str, Any] = {}
        if parsed_page.payload:
            try:
                payload_data = json.loads(parsed_page.payload)
                payload_count = len(payload_data.get("comments", []))
                diagnostics = payload_data.get("diagnostics", {})
            except (AttributeError, json.JSONDecodeError):
                pass
        print(
            f"  extraction diagnostic: html_bytes={len(page_html)}; "
            f"payload_bytes={len(parsed_page.payload)}; candidates={payload_count}; "
            f"dom={diagnostics}"
        )

    post_text, comments = extract_comments(page_html, args.max_comments)
    collected_at = utc_now()
    records: list[dict[str, Any]] = []
    for index, comment in enumerate(comments, start=1):
        item_id = record_id(post_url, comment.text, comment.comment_id)
        if item_id in seen_ids:
            continue
        record: dict[str, Any] = {
            "id": item_id,
            "record_type": "facebook_comment",
            "query": query,
            "post_url": canonicalize_facebook_url(final_url) or post_url,
            "comment_permalink": comment.permalink,
            "comment_index": index,
            "comment_id": comment.comment_id,
            "parent_comment_id": comment.parent_comment_id,
            "reply_depth": comment.depth,
            "comment_text": comment.text,
            "commented_at": comment.commented_at,
            "post_text": post_text,
            "collected_at": collected_at,
            "locale": args.locale,
            "collector": "crawl4ai",
        }
        if args.include_author:
            record["author_display_name"] = comment.author
        records.append(record)
        seen_ids.add(item_id)

    declared = declared_comment_count(page_html)
    if declared:
        from tqdm import tqdm

        tqdm.write(f"  Facebook shows {declared} comments; collected {len(comments)}")
    return len(comments), append_jsonl(args.output, records)


async def run_post(args: argparse.Namespace) -> int:
    post_url = canonicalize_facebook_url(args.post_url)
    if not post_url:
        print("--post-url must be a Facebook post/permalink/video/reel URL.", file=sys.stderr)
        return 2

    seen_ids = load_seen_ids(args.output)
    from tqdm import tqdm

    print("Loading comments. The file is written at the end.", flush=True)
    crawler = await open_crawler(args.profile, args.headless, args.verbose)
    async with crawler:
        with tqdm(desc="comments", unit=" comments", dynamic_ncols=True) as bar:
            track_progress(crawler, bar, args.max_comments)
            found, written = await collect_post(
                crawler, post_url, query=None, args=args, seen_ids=seen_ids
            )
    print(f"Comments visible: {found}; new records written: {written}; output: {args.output}")
    return 0


async def run_search(args: argparse.Namespace) -> int:
    search_url = f"{FACEBOOK_ORIGIN}/search/posts/?q={quote_plus(args.query)}"
    seen_ids = load_seen_ids(args.output)
    crawler = await open_crawler(args.profile, args.headless, args.verbose)
    async with crawler:
        search_result = await crawl_page(
            crawler,
            search_url,
            locale=args.locale,
            scroll_rounds=args.search_scroll_rounds,
            click_rounds=0,
            verbose=args.verbose,
        )
        final_url = str(getattr(search_result, "url", "") or search_url)
        page_html = str(getattr(search_result, "html", "") or "")
        if not getattr(search_result, "success", False):
            message = str(getattr(search_result, "error_message", "search crawl failed"))
            raise RuntimeError(message)
        if is_authentication_page(final_url, page_html):
            raise RuntimeError(
                "Facebook redirected to login/checkpoint. Recreate or refresh the Crawl4AI profile."
            )

        post_urls = discover_post_urls(page_html, args.max_posts)
        if not post_urls:
            print(
                "No Facebook post permalinks were found. Try a more specific query, run with "
                "--show-browser, or verify that the profile can see Facebook search results.",
                file=sys.stderr,
            )
            return 1

        if args.discover_only:
            print(f"Posts discovered: {len(post_urls)}")
            for post_url in post_urls:
                print(post_url)
            return 0

        visible_total = 0
        written_total = 0
        failed = 0
        for position, post_url in enumerate(post_urls, start=1):
            print(f"[{position}/{len(post_urls)}] {post_url}")
            try:
                found, written = await collect_post(
                    crawler,
                    post_url,
                    query=args.query,
                    args=args,
                    seen_ids=seen_ids,
                )
            except RuntimeError as exc:
                failed += 1
                print(f"  warning: {exc}", file=sys.stderr)
                continue
            visible_total += found
            written_total += written
            print(f"  comments visible: {found}; new: {written}")

    print(
        f"Posts discovered: {len(post_urls)}; failed: {failed}; comments visible: "
        f"{visible_total}; new records written: {written_total}; output: {args.output}"
    )
    return 0 if written_total or visible_total else 1


async def run_page(args: argparse.Namespace) -> int:
    """Discover post permalinks from a Facebook Page and collect comments."""
    parts = urlsplit(args.page_url)
    host = parts.netloc.lower().split(":", 1)[0]
    if parts.scheme not in {"http", "https"} or host not in {
        "facebook.com",
        "www.facebook.com",
        "m.facebook.com",
    }:
        print("--page-url must be a Facebook Page URL.", file=sys.stderr)
        return 2

    page_url = urlunsplit(("https", "www.facebook.com", parts.path.rstrip("/"), "", ""))
    seen_ids = load_seen_ids(args.output)
    crawler = await open_crawler(args.profile, args.headless, args.verbose)
    async with crawler:
        page_result = await crawl_page(
            crawler,
            page_url,
            locale=args.locale,
            scroll_rounds=args.page_scroll_rounds,
            click_rounds=0,
            verbose=args.verbose,
        )
        final_url = str(getattr(page_result, "url", "") or page_url)
        page_html = str(getattr(page_result, "html", "") or "")
        if not getattr(page_result, "success", False):
            message = str(getattr(page_result, "error_message", "page crawl failed"))
            raise RuntimeError(message)
        if is_authentication_page(final_url, page_html):
            raise RuntimeError(
                "Facebook redirected to login/checkpoint. Recreate or refresh the Crawl4AI profile."
            )

        post_urls = discover_post_urls(page_html, args.max_posts)
        if not post_urls:
            print(
                "No Facebook post permalinks were found on the Page. Run with --show-browser "
                "or provide a known post URL with the post command.",
                file=sys.stderr,
            )
            return 1

        visible_total = 0
        written_total = 0
        failed = 0
        for position, post_url in enumerate(post_urls, start=1):
            print(f"[{position}/{len(post_urls)}] {post_url}")
            try:
                found, written = await collect_post(
                    crawler,
                    post_url,
                    query=page_url,
                    args=args,
                    seen_ids=seen_ids,
                )
            except RuntimeError as exc:
                failed += 1
                print(f"  warning: {exc}", file=sys.stderr)
                continue
            visible_total += found
            written_total += written
            print(f"  comments visible: {found}; new: {written}")

    print(
        f"Posts discovered: {len(post_urls)}; failed: {failed}; comments visible: "
        f"{visible_total}; new records written: {written_total}; output: {args.output}"
    )
    return 0 if written_total or visible_total else 1


def positive_int(value: str) -> int:
    parsed = int(value)
    if parsed <= 0:
        raise argparse.ArgumentTypeError("must be greater than zero")
    return parsed


def nonnegative_int(value: str) -> int:
    parsed = int(value)
    if parsed < 0:
        raise argparse.ArgumentTypeError("must be zero or greater")
    return parsed


def add_runtime_options(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--profile",
        type=lambda value: Path(value).expanduser().resolve(),
        required=True,
        help="Crawl4AI persistent profile directory containing a manual Facebook login.",
    )
    parser.add_argument(
        "--output",
        type=lambda value: Path(value).expanduser().resolve(),
        default=DEFAULT_OUTPUT,
        help=f"Append-only JSONL output (default: {DEFAULT_OUTPUT}).",
    )
    parser.add_argument("--locale", default="th-TH", help="Browser locale (default: th-TH).")
    parser.add_argument(
        "--show-browser",
        action="store_false",
        dest="headless",
        help="Show Chromium while crawling; useful when diagnosing selectors or login state.",
    )
    parser.set_defaults(headless=True)
    parser.add_argument("--verbose", action="store_true", help="Enable Crawl4AI logs.")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Collect visible comments from Facebook posts related to a news query."
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    auth_parser = subparsers.add_parser("check-auth", help="Verify the saved Facebook profile.")
    add_runtime_options(auth_parser)

    post_parser = subparsers.add_parser("post", help="Collect comments from one post URL.")
    add_runtime_options(post_parser)
    post_parser.add_argument("--post-url", required=True, help="Facebook post URL.")
    post_parser.add_argument("--max-comments", type=positive_int, default=100)
    post_parser.add_argument("--scroll-rounds", type=nonnegative_int, default=8)
    post_parser.add_argument("--click-rounds", type=nonnegative_int, default=6)
    post_parser.add_argument(
        "--include-author",
        action="store_true",
        help="Include visible display names. Disabled by default for data minimization.",
    )

    search_parser = subparsers.add_parser(
        "search", help="Search Facebook posts and collect their visible comments."
    )
    add_runtime_options(search_parser)
    search_parser.add_argument(
        "--query",
        required=True,
        help="News headline, keywords, or canonical news URL to search on Facebook.",
    )
    search_parser.add_argument("--max-posts", type=positive_int, default=5)
    search_parser.add_argument("--max-comments", type=positive_int, default=100)
    search_parser.add_argument("--search-scroll-rounds", type=nonnegative_int, default=6)
    search_parser.add_argument("--scroll-rounds", type=nonnegative_int, default=8)
    search_parser.add_argument("--click-rounds", type=nonnegative_int, default=6)
    search_parser.add_argument(
        "--discover-only",
        action="store_true",
        help="Print discovered post URLs without crawling comments.",
    )
    search_parser.add_argument(
        "--include-author",
        action="store_true",
        help="Include visible display names. Disabled by default for data minimization.",
    )

    page_parser = subparsers.add_parser(
        "page", help="Discover posts on a Facebook Page and collect their visible comments."
    )
    add_runtime_options(page_parser)
    page_parser.add_argument("--page-url", required=True, help="Facebook Page URL.")
    page_parser.add_argument("--max-posts", type=positive_int, default=10)
    page_parser.add_argument("--max-comments", type=positive_int, default=100)
    page_parser.add_argument("--page-scroll-rounds", type=nonnegative_int, default=8)
    page_parser.add_argument("--scroll-rounds", type=nonnegative_int, default=8)
    page_parser.add_argument("--click-rounds", type=nonnegative_int, default=6)
    page_parser.add_argument(
        "--include-author",
        action="store_true",
        help="Include visible display names. Disabled by default for data minimization.",
    )
    return parser


async def async_main(args: argparse.Namespace) -> int:
    if not args.profile.exists() or not args.profile.is_dir():
        print(f"Profile directory does not exist: {args.profile}", file=sys.stderr)
        return 2
    if args.command == "check-auth":
        return await check_auth(args)
    if args.command == "post":
        return await run_post(args)
    if args.command == "search":
        return await run_search(args)
    if args.command == "page":
        return await run_page(args)
    return 2


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        return asyncio.run(async_main(args))
    except KeyboardInterrupt:
        print("Interrupted.", file=sys.stderr)
        return 130
    except RuntimeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
