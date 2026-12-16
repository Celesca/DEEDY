"""Does the Nemotron persona actually drive the attitude? Uses existing labelled R-arm comments only (no GPU)."""
import collections, sys
import numpy as np, pandas as pd
sys.path.insert(0, 'scripts')
from eval_common import *
from label_text import load_labels, key
L = load_labels(); rng = np.random.default_rng(0)
val = lambda c, t: np.mean([(L[key(f"gemma3-12b{v}", c, t)] == "positive") - (L[key(f"gemma3-12b{v}", c, t)] == "negative") for v in ("", "@v2")])
per = {r["idx"]: r for r in read_jsonl(ROOT / "data/personas.jsonl")}; rows = []
for f in (ROOT / "results").glob("real_*.jsonl"):
    for r in read_jsonl(f):
        i = r["campaign_index"] * 160 + (r["seed"] - 1) * 8 + r["slot"]; p = per[i]
        rows.append(dict(model=r["model"], arm=r["arm"], c=r["campaign_index"], idx=i, state=r["state"], v=val(r["campaign"], clean_text(r["text"])), age=p["age"], sex=p["sex"], edu=p["education_level"], occ=p["occupation"]))
d = pd.DataFrame(rows); d["r"] = d.v - d.groupby(["model", "arm", "c"]).v.transform("mean"); W = d.pivot_table(index="idx", columns=["model", "arm"], values="r")
camp = np.array(W.index) // 160
def corr(a, b):
    x, y = W[a].values, W[b].values; o = np.corrcoef(x, y)[0, 1]; n = []
    for _ in range(2000):
        z = y.copy()
        for c in range(5): m = camp == c; z[m] = rng.permutation(z[m])
        n.append(np.corrcoef(x, z)[0, 1])
    return round(o, 3), round(float(np.mean(np.abs(n) >= abs(o))), 4)
G, Q = "gemma3-12b", "qwen3-8b"
print("same persona, no state: do two independent runs agree on the attitude? (r, perm p)")
for a, b in [((G, "R_base"), (Q, "R_base")), ((G, "R_base"), (G, "R_style")), ((Q, "R_base"), (Q, "R_style")), ((G, "R_style"), (Q, "R_style"))]: print("  ", a, b, corr(a, b))
print("same random state, no persona: upper reference"); print("  ", corr((G, "R_full_none"), (Q, "R_full_none")))
eta = lambda x, g: float(sum(len(y) * (y.mean() - x.mean()) ** 2 for _, y in x.groupby(g)) / ((x - x.mean()) ** 2).sum())
d["ageb"] = pd.cut(d.age, [17, 29, 44, 59, 120], labels=["18-29", "30-44", "45-59", "60+"]).astype(str)
for m in (G, Q):
    for a in ("R_base", "R_style", "R_full"):
        x = d[(d.model == m) & (d.arm == a)]; print(m, a, "share of attitude variance: ", {k: round(eta(x.r, x[k]), 3) for k in ("ageb", "sex", "edu")}, "state", round(eta(x.r, x.state), 3) if a == "R_full" else "-", "| mean valence by age", x.groupby("ageb").v.mean().round(2).to_dict())
g = pd.read_csv(ROOT / "results/goal_metrics.csv", encoding="utf-8-sig"); g = g[g.model != "ref"]
print("corr across arms: neg_gap~jsd", round(g.neg_gap.corr(g.jsd), 2), "coverage~jsd", round(g.coverage.corr(g.jsd), 2), "vendi~jsd", round(g.vendi.corr(g.jsd), 2), "vendi~coverage", round(g.vendi.corr(g.coverage), 2))
nd = [i for i, r in g.iterrows() if not ((g.jsd <= r.jsd) & (g.coverage >= r.coverage) & ((g.jsd < r.jsd) | (g.coverage > r.coverage))).any()]
print("Pareto front (jsd down, coverage up):\n", g.loc[nd, ["model", "arm", "jsd", "coverage", "vendi", "c2st", "neg"]].round(3).to_string())
