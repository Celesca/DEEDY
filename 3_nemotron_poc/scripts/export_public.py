"""Compact, shareable exports: no real comments, no style samples. Writes results/public/{drafts,comments}.jsonl.gz."""
import gzip, json, re, sys
sys.path.insert(0, 'scripts')
from eval_common import *
from label_text import load_labels, key
L = load_labels(); O = ROOT / "results/public"; O.mkdir(exist_ok=True)
norm = lambda t: re.sub(r"[\W_]+", "", t).lower()
RAW = [r["text"].strip() for rs in load_real_comments(REAL_COMMENTS).values() for r in rs]; SAME = {norm(t) for t in RAW if len(norm(t)) >= 12}; LONG = [t for t in RAW if len(t) >= 25]
copied = lambda t: norm(t) in SAME or any(x in t for x in LONG)  # the model repeated a real comment: text is withheld, labels stay
def row(r, **kw):
    t = clean_text(r["text"]); lab = [L.get(key(k, r["campaign"], t)) for k in ("gemma3-12b", "gemma3-12b@v2", "qwen3-8b")]
    return dict(model=r["model"], campaign=CAMPAIGN_EN[r["campaign"]], person=r["campaign_index"] * 160 + (r["seed"] - 1) * 8 + r["slot"], mood=r["state"], text=None if copied(t) else t, copied=copied(t), label_gemma_v1=lab[0], label_gemma_v2=lab[1], label_qwen=lab[2], **kw)
def dump(name, rows):
    with gzip.GzipFile(O / name, "wb", mtime=0) as f: f.write("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows).encode())
    print(name, len(rows), "withheld", sum(r["copied"] for r in rows), (O / name).stat().st_size)
M = ("qwen3-8b", "gemma3-12b")
dump("drafts.jsonl.gz", [row(r, pool=f) for f in ("pool", "pool_bridge", "pool_bridge2") for m in M if (ROOT / f"results/{f}_{m}.jsonl").exists() for r in read_jsonl(ROOT / f"results/{f}_{m}.jsonl")])
want = {"real": ["R_full"], "real_cal_bridge": ["D_random"], "real_sel": ["D_persona_c"], "real_final": ["E_persona", "E_random"]}
dump("comments.jsonl.gz", [row(r, arm=r["arm"]) for f, a in want.items() for m in M for r in read_jsonl(ROOT / f"results/{f}_{m}.jsonl") if r["arm"] in a])
