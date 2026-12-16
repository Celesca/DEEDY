"""Label sentiment from text alone, with one labeller for real AND synthetic comments. Cached by (labeller, campaign, text)."""
import argparse, hashlib, json, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import requests
sys.path.insert(0, str(Path(__file__).resolve().parent))
from eval_common import ROOT, REAL_COMMENTS, load_real_comments, load_calls, clean_text, is_tag_only

SYS = """You label the sentiment of one Thai social-media comment posted under a campaign post.
Judge the commenter's attitude towards the campaign, its product, brand, organiser or presenter.
negative = complaint, distrust, mockery, sarcasm at its expense, disappointment, saying it is too expensive/unfair/inconvenient.
positive = liking, wanting it, praise, excitement, intention to buy or join, affectionate or happy emoji.
neutral = plain question, information, tagging a friend or a bare name, off-topic, laughter or a joke with no clear target, unclear.
Thai sarcasm counts as negative even when the words look positive. Answer with one word."""
SYS_V2 = """You label the sentiment of one Thai social-media comment posted under a campaign post: the commenter's attitude towards the campaign, its product, brand, organiser or presenter.
negative = ONLY when the comment clearly criticises, complains, distrusts, insults, or mocks the campaign/product/presenter, or clearly says it is too expensive, unfair or badly run.
positive = liking, wanting it, praise, excitement, support, intention to buy or join, affectionate or happy emoji. Wanting it but regretting that it is sold out, far away, or not in one's province is positive, not negative.
neutral = question, request for information, suggestion without complaint, tagging or inviting a friend, off-topic, self-deprecating joke, laughter, wordplay without a clear insult, or anything unclear.
Swear words and rude pronouns are ordinary informal Thai and are not negative by themselves. If you are not sure that the comment is negative, do not choose negative. Answer with one word."""
PROMPTS = {"v1": SYS, "v2": SYS_V2}
key = lambda lab, c, t: hashlib.sha256("\x1f".join((lab, c, t)).encode()).hexdigest()
CACHE = ROOT / "results/labels.jsonl"

def load_labels():
    return {r["key"]: r["sentiment"] for r in map(json.loads, CACHE.open(encoding="utf-8"))} if CACHE.exists() else {}

def label(items, labeller, base="http://localhost:8000/v1", conc=96):
    """items: iterable of (campaign, text). Appends missing labels to the cache."""
    have = load_labels(); todo = sorted({i for i in items if key(labeller, *i) not in have})
    s = requests.Session(); s.mount("http://", requests.adapters.HTTPAdapter(pool_maxsize=conc))
    model, _, ver = labeller.partition("@")
    def one(it):
        b = {"model": model, "temperature": 0, "max_tokens": 4, "messages": [{"role": "system", "content": PROMPTS[ver or "v1"]},
             {"role": "user", "content": f"Campaign: {it[0]}\nComment: {it[1]}"}],
             "structured_outputs": {"choice": ["negative", "neutral", "positive"]}}
        if "qwen" in labeller: b["chat_template_kwargs"] = {"enable_thinking": False}
        r = s.post(base + "/chat/completions", json=b, timeout=300); r.raise_for_status()
        v = r.json()["choices"][0]["message"]["content"].strip()
        assert v in ("negative", "neutral", "positive"), v
        return {"key": key(labeller, *it), "labeller": labeller, "campaign": it[0],
                "text_sha256": hashlib.sha256(it[1].encode()).hexdigest(), "sentiment": v}
    with CACHE.open("a", encoding="utf-8") as f, ThreadPoolExecutor(conc) as ex:
        for r in ex.map(one, todo): f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"{labeller}: {len(todo)} newly labelled")

if __name__ == "__main__":
    p = argparse.ArgumentParser(); p.add_argument("--model", required=True); p.add_argument("--skip-real", action="store_true"); a = p.parse_args()
    items = [] if a.skip_real else [(c, r["text"]) for c, rs in load_real_comments(REAL_COMMENTS).items() for r in rs]
    for r in load_calls(ROOT / "results")[0]:
        if r["status"] == "ok": items += [(r["campaign"], clean_text(x["text"])) for x in r["agents"] if clean_text(x["text"])]
    for f in [*(ROOT / "results").glob("real_*.jsonl"), *(ROOT / "results").glob("pool_*.jsonl")]:
        items += [(r["campaign"], clean_text(r["text"])) for r in map(json.loads, f.open(encoding="utf-8"))]
    label(items, a.model)
