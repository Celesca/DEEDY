import json, sys
import numpy as np
from scipy.optimize import minimize
sys.path.insert(0, 'scripts')
from eval_common import *
from label_text import load_labels, key
from experiments.run_llm_exp45 import load_scenarios
L = load_labels(); G, Q = "gemma3-12b", "qwen3-8b"; camp = np.arange(800) // 160
C = [s.name for s in load_scenarios(REPO / "experiments/exp45_scenarios.json")]
soft = lambda c, t: np.mean([[L[key(f"gemma3-12b{v}", c, t)] == s for s in SENTIMENTS] for v in ("", "@v2")], axis=0)
RC = load_real_comments(REAL_COMMENTS); real = np.array([np.mean([soft(c, r["text"]) for r in RC[c] if not is_tag_only(r["text"])], 0) for c in C])
cen = lambda x: x - np.array([x[camp == k].mean() for k in range(5)])[camp]; r_ = lambda x, y: np.corrcoef(cen(x), cen(y))[0, 1]
D = {}
for m in (G, Q):
    A = {r["idx"]: r for r in read_jsonl(ROOT / f"results/appraisal_{m}.jsonl") if r["who"] == "th"}; X = np.array([A[i]["relevance"] + A[i]["value"] + A[i]["trust"] - A[i]["hassle"] - A[i]["access_difficulty"] for i in range(800)], float)
    P = {}; 
    for r in read_jsonl(ROOT / f"results/pool_bridge_{m}.jsonl"): P[r["campaign_index"] * 160 + (r["seed"] - 1) * 8 + r["slot"], SENTIMENTS.index(r["state"])] = r
    D[m] = cen(X), P, np.array([[soft(C[i // 160], clean_text(P[i, s]["text"])) for s in range(3)] for i in range(800)])
def select(m, sd, mode, ns=0):
    X, P, F = D[m]; nz = np.random.default_rng([stable_seed("sweep", m) % 2**32, ns]).normal(size=800); z = X / X.std() + sd * nz + 1e-6 * nz; pick = np.zeros(800, int)
    for c in range(5):
        o, me = camp != c, camp == c; t = real[[k for k in range(5) if k != c]].mean(0)
        if mode == "state": M = F[o].mean(0); q = minimize(lambda v: ((v @ M - t) ** 2).sum(), np.ones(3) / 3, bounds=[(0, 1)] * 3, constraints={"type": "eq", "fun": lambda v: v.sum() - 1}).x
        else: q = t
        lo, hi = np.quantile(z[o], [min(1, q[0]), min(1, q[0] + q[1])]); w = np.where(z < lo, 0, np.where(z < hi, 1, 2))
        pick[me] = w[me] if mode == "state" else np.array([np.argmax(F[i][:, w[i]] + 1e-3 * (np.arange(3) == w[i])) for i in np.where(me)[0]])
    return pick, z
if __name__ == "__main__":
    print("appraisal r", round(r_(D[G][0], D[Q][0]), 3))
    for mode in ("state", "verified"):
        for sd in (0, .25, .5, 1):
            o = []
            for ns in range(20 if sd else 1):
                S = {m: select(m, sd, mode, ns) for m in (G, Q)}; V = {m: np.array([D[m][2][i, S[m][0][i]] for i in range(800)]) for m in S}; val = {m: V[m][:, 2] - V[m][:, 0] for m in S}
                o.append([r_(S[G][1], S[Q][1]), r_(val[G], val[Q])] + [f(m) for m in (Q, G) for f in (lambda m: V[m][:, 0].mean(), lambda m: np.mean([abs(V[m][camp == c, 0].mean() - real[c, 0]) for c in range(5)]), lambda m: np.mean([js_distance(list(real[c]), list(V[m][camp == c].mean(0))) for c in range(5)]), lambda m: r_(D[m][0], val[m]))])
            print(mode, sd, dict(zip(["r_z", "r_comment", "Q_neg", "Q_gap", "Q_jsd", "Q_score~text", "G_neg", "G_gap", "G_jsd", "G_score~text"], np.mean(o, 0).round(3).tolist())))
