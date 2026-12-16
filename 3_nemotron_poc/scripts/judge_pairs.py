"""Pairwise real-vs-synthetic judge (as in the paper: both A/B orders). Realism = share of judgments where the synthetic one is taken for real; 0.5 = indistinguishable."""
import collections, json, random, sys
from concurrent.futures import ThreadPoolExecutor
import numpy as np, requests
sys.path.insert(0, 'scripts')
from eval_common import *
J = sys.argv[1]; NP = 40
SYS = "You see two Thai comments, A and B, posted under the same campaign post. Exactly one was typed by a real person; the other was written by an AI imitating one. Which one was typed by the real person? Answer A or B only."
R = {c: [r["text"] for r in rs if not is_tag_only(r["text"])] for c, rs in load_real_comments(REAL_COMMENTS).items()}
D = collections.defaultdict(list)
for r in load_calls(ROOT / "results")[0]:
    if r["status"] == "ok" and r["arm"] in ("deedy8", "nemo_us", "nemo_th", "none_att", "nemo_th_att"):
        D[r["model"], r["arm"], r["campaign"]] += [clean_text(x["text"]) for x in r["agents"] if x["action"] in ("comment", "reply") and clean_text(x["text"])]
for f in (ROOT / "results").glob("real_*.jsonl"):
    for r in read_jsonl(f): D[r["model"], r["arm"], r["campaign"]].append(clean_text(r["text"]))
jobs = []
for k, ts in D.items():
    g = random.Random(stable_seed(*k)); s = g.sample(ts, min(NP, len(ts))); q = random.Random(stable_seed("real", k[2])).sample(R[k[2]], NP)  # same real comments for every arm
    for a, b in zip(s, q): jobs += [(k, a, b, 0), (k, a, b, 1)]
S = requests.Session(); S.mount("http://", requests.adapters.HTTPAdapter(pool_maxsize=64))
def one(j):
    k, syn, real, o = j; A, B = (syn, real) if o == 0 else (real, syn)
    b = {"model": J, "temperature": 0, "max_tokens": 2, "structured_outputs": {"choice": ["A", "B"]}, "messages": [{"role": "system", "content": SYS}, {"role": "user", "content": f"Campaign: {k[2]}\nA: {A}\nB: {B}"}]}
    if "qwen" in J: b["chat_template_kwargs"] = {"enable_thinking": False}
    r = S.post("http://localhost:8000/v1/chat/completions", json=b, timeout=300); r.raise_for_status(); c = r.json()["choices"][0]["message"]["content"].strip()
    return k, float((c == "A") == (o == 0)), c
with ThreadPoolExecutor(64) as ex: out = list(ex.map(one, jobs))
P = collections.defaultdict(list)
for i in range(0, len(out), 2): P[out[i][0][:2]].append((out[i][1] + out[i + 1][1]) / 2)
g = np.random.default_rng(0); res = []
for k, v in sorted(P.items()):
    v = np.array(v); b = [g.choice(v, len(v)).mean() for _ in range(2000)]; res.append(dict(judge=J, model=k[0], arm=k[1], pairs=len(v), realism=float(v.mean()), lo=float(np.quantile(b, .025)), hi=float(np.quantile(b, .975)), consistent=float(np.mean(v != .5)))); print({a: (round(x, 3) if isinstance(x, float) else x) for a, x in res[-1].items()})
print("A-share", np.mean([o[2] == "A" for o in out])); json.dump(res, open(ROOT / f"results/judge_{J}.json", "w"), indent=1)
