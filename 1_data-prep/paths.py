"""Where every script in 1_data-prep reads and writes. Change locations here only.

New crawls go to DATA, which is gitignored: it holds user text, and the repository is public.

The scripts put this folder on sys.path themselves. If you copy a script elsewhere on its
own, such as to a cluster, copy this file next to it.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parent
TOPICS = ROOT / "topics"  # what to crawl and label

DATA = ROOT / "data"
FACEBOOK = DATA / "facebook"  # facebook_<topic>.jsonl and labels/
TIKTOK = DATA / "tiktok"  # same layout as FACEBOOK
BLUESKY = DATA / "bluesky"  # <topic>/posts.jsonl and labels/
APIFY = DATA / "apify"  # <topics file name>.jsonl

# The archived Thai dataset. MiroFish_App and 3_evo-calibration read these files at these
# paths, so they stay where they were written. New crawls never write here.
THAI_ARCHIVE = ROOT / "apify" / "data"

CRAWL4AI = ROOT / "crawl4ai-comments-query"
