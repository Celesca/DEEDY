"""After the appraisal bridge: does the same Nemotron person get the same attitude from two different models (independent noise)?"""
import sys, numpy as np, pandas as pd
sys.path.insert(0, 'scripts')
from eval_common import *
from label_text import load_labels, key
L = load_labels(); rng = np.random.default_rng(0); G, Q = "gemma3-12b", "qwen3-8b"; camp = np.arange(800) // 160
val = lambda c, t: np.mean([(L[key(f"gemma3-12b{v}", c, t)] == "positive") - (L[key(f"gemma3-12b{v}", c, t)] == "negative") for v in ("", "@v2")])
cen = lambda x: x - np.array([x[camp == k].mean() for k in range(5)])[camp]
def corr(x, y):
    x, y = cen(x), cen(y); o = np.corrcoef(x, y)[0, 1]; n = []
    for _ in range(5000):
        z = y.copy()
        for c in range(5): z[camp == c] = rng.permutation(z[camp == c])
        n.append(np.corrcoef(x, z)[0, 1])
    b = [np.corrcoef(x[i], y[i])[0, 1] for i in rng.integers(0, 800, (2000, 800))]
    return f"r={o:.3f} CI[{np.quantile(b,.025):.3f},{np.quantile(b,.975):.3f}] perm p={np.mean(np.abs(n) >= abs(o)):.4f}"
A = {m: {r["idx"]: r for r in read_jsonl(ROOT / f"results/appraisal_{m}.jsonl") if r["who"] == "th"} for m in (G, Q)}
K = ["relevance", "value", "trust", "hassle", "access_difficulty"]; sc = {m: np.array([A[m][i]["relevance"] + A[m][i]["value"] + A[m][i]["trust"] - A[m][i]["hassle"] - A[m][i]["access_difficulty"] for i in range(800)], float) for m in (G, Q)}
print("appraisal score, gemma vs qwen, within campaign:", corr(sc[G], sc[Q])); [print("  ", k, corr(*(np.array([A[m][i][k] for i in range(800)], float) for m in (G, Q)))) for k in K]
def arm(m, a):
    v = np.full(800, np.nan)
    for r in read_jsonl(ROOT / f"results/real_sel_{m}.jsonl"):
        if r["arm"] == a: v[r["campaign_index"] * 160 + (r["seed"] - 1) * 8 + r["slot"]] = val(r["campaign"], clean_text(r["text"]))
    return v
for a in ("D_persona_c", "D_persona"): print("comment attitude, gemma vs qwen", a, corr(arm(G, a), arm(Q, a)))
per = {r["idx"]: r for r in read_jsonl(ROOT / "data/personas.jsonl")}; d = pd.DataFrame(dict(age=[per[i]["age"] for i in range(800)], edu=[per[i]["education_level"] for i in range(800)], c=camp, s=(cen(sc[G]) / sc[G].std() + cen(sc[Q]) / sc[Q].std()) / 2))
d["ageb"] = pd.cut(d.age, [17, 29, 44, 59, 120], labels=["18-29", "30-44", "45-59", "60+"]); print(d.pivot_table(index="ageb", columns="c", values="s", observed=True).round(2).to_string())
from experiments.run_llm_exp45 import load_scenarios; print([s.name[:12] for s in load_scenarios(REPO / "experiments/exp45_scenarios.json")])
for m in (Q, G):
    x = [r for r in read_jsonl(ROOT / f"results/real_sel_{m}.jsonl") if r["arm"] == "D_persona_c" and r["state"] == "negative"]; x = x or [r for r in read_jsonl(ROOT / f"results/real_sel_{m}.jsonl") if r["arm"] == "D_persona_c" and val(r["campaign"], clean_text(r["text"])) == -1]
    for r in np.random.default_rng(2).choice(x, 6, replace=False): print(m, r["campaign"][:8], "|", r["trigger"], "|", r["text"][:120])
