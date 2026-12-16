"""Amendment 5b: 8 drafts per person, averaged appraisals, label-verified selection. Reports the whole sweep; writes arms E_persona (sd 0, within-campaign rank) and E_random (same drafts, persona score replaced by noise)."""
import json, sys
import numpy as np
sys.path.insert(0, 'scripts')
from eval_common import *
from label_text import load_labels, key
from experiments.run_llm_exp45 import load_scenarios
L = load_labels(); G, Q = "gemma3-12b", "qwen3-8b"; camp = np.arange(800) // 160; C = [s.name for s in load_scenarios(REPO / "experiments/exp45_scenarios.json")]
soft = lambda c, t: np.mean([[L[key(f"gemma3-12b{v}", c, t)] == s for s in SENTIMENTS] for v in ("", "@v2")], axis=0)
indep = lambda c, t: np.array([L.get(key("qwen3-8b", c, t)) == s for s in SENTIMENTS], float)
RC = load_real_comments(REAL_COMMENTS); RT = [[r["text"] for r in RC[c] if not is_tag_only(r["text"])] for c in C]
real, realQ = (np.array([np.mean([f(c, t) for t in ts], 0) for c, ts in zip(C, RT)]) for f in (soft, indep))
cen = lambda x: x - np.array([x[camp == k].mean() for k in range(5)])[camp]; r_ = lambda x, y: np.corrcoef(cen(x), cen(y))[0, 1]
K = ["relevance", "value", "trust", "access_difficulty", "hassle"]; SG = np.array([1, 1, 1, -1, -1]); D = {}
for m in (G, Q):
    R = np.zeros((800, 5, 5))
    for r in read_jsonl(ROOT / f"results/appraisal_{m}.jsonl"):
        if r["who"] == "th": R[r["idx"], 0] = [r[k] for k in K]
    for r in read_jsonl(ROOT / f"results/appraisal_rep_{m}.jsonl"): R[r["idx"], r["rep"] + 1] = [r[k] for k in K]
    P = [[] for _ in range(800)]
    for f in ("pool_bridge", "pool_bridge2"):
        for r in read_jsonl(ROOT / f"results/{f}_{m}.jsonl"): P[r["campaign_index"] * 160 + (r["seed"] - 1) * 8 + r["slot"]].append(r)
    assert all(len(p) == 8 for p in P); D[m] = R, P, *(np.array([[f(C[i // 160], clean_text(d["text"])) for d in p] for i, p in enumerate(P)]) for f in (soft, indep))
sc = lambda m, reps, n: cen((D[m][0][:, reps, :n].mean(1) * SG[:n]).sum(1))
def pick(m, sd, n=4, ns=0, rnd=False):
    x = sc(m, list(range(5)), n); g = np.random.default_rng([stable_seed("final", m, rnd) % 2**32, ns]); z = g.normal(size=800) if rnd else x / x.std() + (sd + 1e-6) * g.normal(size=800); F = D[m][2]; P = D[m][1]; o_ = np.zeros(800, int)
    for c in range(5):
        o = camp != c; t = real[[k for k in range(5) if k != c]].mean(0); lo, hi = np.quantile(z[camp == c], [t[0], t[0] + t[1]])
        for i in np.where(camp == c)[0]: w = 0 if z[i] < lo else 1 if z[i] < hi else 2; o_[i] = np.argmax([F[i, d, w] + 1e-3 * (P[i][d]["state"] == SENTIMENTS[w]) for d in range(8)])
    return z, o_
if __name__ == "__main__":
    for n, lab in ((5, "with hassle"), (4, "without hassle")): print(lab, "cross-model r: 1 appraisal", round(r_(sc(G, [0], n), sc(Q, [0], n)), 3), "| mean of 5", round(r_(sc(G, list(range(5)), n), sc(Q, list(range(5)), n)), 3), "| same model split-half", [round(r_(sc(m, [1, 2], n), sc(m, [3, 4], n)), 3) for m in (Q, G)])
    J = lambda V, T: np.mean([js_distance(list(T[c]), list(V[camp == c].mean(0))) for c in range(5)])
    for nm, sd, rnd in [("persona", 0, 0), ("persona", .25, 0), ("persona", .5, 0), ("persona", 1, 0), ("random", 0, 1)]:
        o = []
        for ns in range(20):
            S = {m: pick(m, sd, 4, ns, bool(rnd))[1] for m in (G, Q)}; V = {(m, j): np.array([D[m][j][i, S[m][i]] for i in range(800)]) for m in S for j in (2, 3)}; v = {k: x[:, 2] - x[:, 0] for k, x in V.items()}
            o.append([r_(v[G, 2], v[Q, 2]), r_(v[G, 3], v[Q, 3])] + [y for m in (Q, G) for y in (V[m, 2][:, 0].mean(), np.mean([abs(V[m, 2][camp == c, 0].mean() - real[c, 0]) for c in range(5)]), J(V[m, 2], real), V[m, 3][:, 0].mean(), J(V[m, 3], realQ), r_(sc(m, list(range(5)), 4), v[m, 3]))])
        print(nm, sd, {a: round(float(b), 3) for a, b in zip(["r_persona", "r_persona_indep"] + [f"{m}_{x}" for m in "QG" for x in ("neg", "gap", "jsd", "neg_indep", "jsd_indep", "score~text_indep")], np.mean(o, 0))})
    print("indep labeller: real neg", realQ[:, 0].round(2), realQ[:, 0].mean().round(3), "LOO jsd", round(float(np.mean([js_distance(list(realQ[c]), list(np.delete(realQ, c, 0).mean(0))) for c in range(5)])), 3), "uniform", round(float(np.mean([js_distance(list(x), [1/3]*3) for x in realQ])), 3))
    rng = np.random.default_rng(0); S = {m: pick(m, 0)[1] for m in (G, Q)}; a, b = (cen(np.array([D[m][3][i, S[m][i]] @ [-1, 0, 1] for i in range(800)])) for m in (G, Q)); ob = np.corrcoef(a, b)[0, 1]
    print("sd 0, independent labeller: r", ob.round(3), "perm p", np.mean([abs(np.corrcoef(a, np.concatenate([rng.permutation(b[camp == c]) for c in range(5)]))[0, 1]) >= abs(ob) for _ in range(5000)]))
    for m in (G, Q): (ROOT / f"results/real_final_{m}.jsonl").write_text("".join(json.dumps({**D[m][1][i][k], "arm": arm}, ensure_ascii=False) + "\n" for arm, rnd in (("E_persona", False), ("E_random", True)) for i, k in enumerate(pick(m, 0, 4, 0, rnd)[1])), encoding="utf-8")
