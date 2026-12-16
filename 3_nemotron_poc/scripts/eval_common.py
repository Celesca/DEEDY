"""Shared loaders and text heuristics for the evaluation scripts (owner: eval agent)."""
from __future__ import annotations

import functools
import re
import sys
import unicodedata
from pathlib import Path

sys.dont_write_bytecode = True  # importing the repo must not touch its __pycache__

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent / "MiroFish_App"
DATA_PREP = ROOT.parent / "1_data-prep" / "apify" / "data"
REAL_COMMENTS = DATA_PREP / "social_comments_crawled.jsonl"
TARGET_CSV = DATA_PREP / "campaign_sentiment_summary.csv"
sys.path.insert(0, str(REPO))

from experiments.run_llm_exp45 import (  # noqa: E402
    ACTIONS, SENTIMENTS, js_distance, load_targets, read_jsonl, stable_seed,
)
from experiments.run_llm_judge_exp45 import (  # noqa: E402
    load_real_comments, sanitize_comment, text_sha256,
)

# Order of exp45_scenarios.json (campaign_index 0-4) is read from the calls file, not assumed here.
ARM_ORDER = ["none", "deedy8", "nemo_us", "nemo_demo", "nemo_th", "deedy8_att", "nemo_us_att", "nemo_th_att"]
CAMPAIGN_EN = {
    "Parameter Gelato": "Parameter Gelato",
    "KFC Bucket Ware": "KFC Bucket Ware",
    "MK Buffet": "MK Buffet",
    "วิ่งแลกแว่น | Top Charoen": "Run-for-glasses (Top Charoen)",
    "ไทยช่วยไทยพลัส": "Thai Chuay Thai Plus",
}
# Text that a user would actually post. 'like'/'silence' agents may still carry a text field; that is
# never visible to anyone, and real comments only come from people who commented.
POSTED_ACTIONS = ("comment", "reply", "share")


def sort_arms(arms):
    return sorted(arms, key=lambda a: (ARM_ORDER.index(a) if a in ARM_ORDER else 99, a))


def load_calls(results_dir: Path, pattern: str = "calls_*.jsonl"):
    """Return (latest record per job_key, n_files). A torn last line (crash mid-write) is skipped."""
    import json
    latest: dict[str, dict] = {}
    paths = sorted(Path(results_dir).glob(pattern))
    for path in paths:
        with path.open(encoding="utf-8") as fh:
            for line in fh:
                if not line.strip():
                    continue
                try:
                    rec = json.loads(line)
                except json.JSONDecodeError:
                    print(f"warning: skipped a malformed line in {path.name}", file=sys.stderr)
                    continue
                latest[rec["job_key"]] = rec
    return list(latest.values()), len(paths)


def clean_text(value) -> str:
    return sanitize_comment(value)[0]


# ---------------------------------------------------------------- tag-only / emoji-only heuristics
_LATIN_WORD = re.compile(r"^[A-Za-zÀ-ɏ'’.\-]+$")
_THAI_WORD = re.compile(r"^[\u0E00-\u0E7F.]+$")
# Latin tokens that are ordinary comment words or brands, so a comment made of them is not a friend tag.
_LATIN_STOP = set(
    "kfc mk ok okay okey good nice wow yes no up love like want need go cute very so the a i my you me it is "
    "this that in on to for and of new lol omg haha best great thank thanks please pls free sale price promotion "
    "buffet bucket ware gelato parameter top charoen app facebook tiktok line ig shopee lazada inbox cf f hello hi "
    "bkk bangkok thailand thai plus real fake save follow share yummy delicious sorry sold out done join run running "
    "fighting mention url email phone what why how where when who not never only just we they one two lets let".split()
)
# Thai tokens which show that the comment says something.
_THAI_CONTENT = re.compile(
    "ไป|มา|กิน|ซื้อ|เอา|อยาก|ไหม|มั้ย|มั๊ย|ไม|ค่ะ|คะ|ครับ|คับ|จ้า|จ้ะ|นะ|ไม่|ได้|ดี|รอ|ต่อ|แลก|วิ่ง|น่ารัก|อร่อย|สาขา|ราคา|"
    "แพง|ถูก|ของ|แว่น|หมด|เลย|แล้ว|ยัง|ที่|มี|จัด|สู้|เดิน|ขอ|ให้|ชอบ|สนใจ|โครงการ|บาท|คน|เท่า|เหมือน|ทำ|เป็น"
)


@functools.lru_cache(maxsize=1)
def _thai_names():
    from pythainlp.corpus import thai_family_names, thai_female_names, thai_male_names
    return frozenset(thai_male_names()) | frozenset(thai_female_names()), frozenset(thai_family_names())


def strip_symbols(text: str) -> str:
    """Remove emoji, pictographs and punctuation; keep letters, combining marks, digits, spaces, . - '."""
    out = []
    for ch in text:
        cat = unicodedata.category(ch)
        if cat[0] in "LN" or cat in ("Mn", "Mc") and "\u0E00" <= ch <= "\u0E7F" or ch in " .-'’":
            out.append(ch)
        else:
            out.append(" ")
    return re.sub(r"\s+", " ", "".join(out)).strip(" .-'’")


def is_emoji_only(text: str) -> bool:
    body = text.replace("[MENTION]", "").strip()
    return bool(body) and not strip_symbols(body)


def is_tag_only(text: str) -> bool:
    """Deterministic: True when a sanitised comment is only friend name(s)/mention(s), optionally with emoji.

    A name plus anything longer than one short Thai interjection/nickname (<= 8 characters) is NOT tag-only.
    """
    had_mention = "[MENTION]" in text
    body = strip_symbols(text.replace("[MENTION]", " "))
    if not body:
        return had_mention
    if re.search(r"\d", body):
        return False
    tokens = body.split()
    if not 1 <= len(tokens) <= 6:
        return False
    latin = [t for t in tokens if _LATIN_WORD.match(t)]
    thai = [t for t in tokens if _THAI_WORD.match(t)]
    if len(latin) + len(thai) != len(tokens):  # mixed-script token, e.g. "Tangบุฟเฟ่"
        return False
    if any(t.lower().strip(".") in _LATIN_STOP for t in latin):
        return False
    given, family = _thai_names()
    if latin and not thai:
        capital = sum(t[0].isupper() for t in latin)
        if len(latin) == 1:
            return bool(re.match(r"^[A-Z][a-z]{2,}$", latin[0]))
        return capital >= len(latin) - 1 and len(latin) % 2 == 0 or capital == len(latin)
    if any(_THAI_CONTENT.search(t) and t not in given and t not in family for t in thai):
        return False
    if latin:  # Latin name plus a short Thai nickname
        return all(t[0].isupper() for t in latin) and len(thai) == 1 and len(thai[0]) <= 8
    # Thai-script names: 2-4 chunks with a known given name first or a known surname second.
    if not 2 <= len(thai) <= 4 or any(len(t) < 2 for t in thai):
        return False
    if thai[0] in given and (thai[1] in family or thai[1] not in _thai_words()):
        return True
    return thai[1] in family and thai[0] not in _thai_words()


@functools.lru_cache(maxsize=1)
def _thai_words():
    from pythainlp.corpus import thai_words
    return frozenset(thai_words())
