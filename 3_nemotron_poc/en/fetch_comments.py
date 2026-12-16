"""Official YouTube Data API v3, commentThreads.list. Needs YOUTUBE_API_KEY in the environment; the key is sent as a header and never printed or saved.
Keeps text, like count and date only: no usernames, channel ids or comment ids. Writes en/data/comments_raw.jsonl."""
import json, os, re, sys, time
from pathlib import Path
import requests
EN = Path(__file__).parent; key = os.environ.get("YOUTUBE_API_KEY"); out = EN / "data/comments_raw.jsonl"
if not key: sys.exit("YOUTUBE_API_KEY is not set")
if out.exists(): sys.exit(f"{out} exists; delete it yourself to collect again")
MAX_PAGES = 30; rows, units = [], 0
for c, s in enumerate(json.loads((EN / "scenarios.json").read_text(encoding="utf-8"))):
    tok, n = None, 0
    for _ in range(MAX_PAGES):
        p = {"part": "snippet", "videoId": s["video_id"], "maxResults": 100, "order": "relevance", "textFormat": "plainText", **({"pageToken": tok} if tok else {})}
        r = requests.get("https://www.googleapis.com/youtube/v3/commentThreads", params=p, headers={"X-Goog-Api-Key": key}, timeout=60); units += 1
        if r.status_code != 200: print(s["name"], r.status_code, (r.json().get("error", {}).get("errors") or [{}])[0].get("reason")); break
        j = r.json()
        for it in j.get("items", []):
            q = it["snippet"]["topLevelComment"]["snippet"]; t = re.sub(r"@[\w.\-]+", "[MENTION]", q["textDisplay"]); rows.append(dict(ad=c, text=t, likes=q["likeCount"], published=q["publishedAt"][:10])); n += 1
        tok = j.get("nextPageToken")
        if not tok: break
        time.sleep(0.1)
    print(s["name"], n)
out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8"); print("comments", len(rows), "quota units", units)
