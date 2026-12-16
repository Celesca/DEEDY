"""Goal metrics (DESIGN.md Amendment 2): negative share, JSD, realism. Every arm = its visible comment texts, equal n per campaign for text metrics."""
import argparse, collections, itertools, json, sys, warnings
import numpy as np, pandas as pd
sys.path.insert(0, 'scripts'); warnings.filterwarnings("ignore")
from eval_common import *
from label_text import load_labels, key
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import StratifiedKFold, cross_val_predict
from sklearn.metrics import roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.neighbors import NearestNeighbors
p = argparse.ArgumentParser(); p.add_argument("--device", default="cuda"); p.add_argument("--boot", type=int, default=4000); a = p.parse_args()
L = load_labels(); R = load_real_comments(REAL_COMMENTS); T = load_targets(TARGET_CSV); C = list(T); rng = np.random.default_rng(0)
_jd = js_distance
def js_distance(p, q): return _jd(list(map(float, p)), list(map(float, q)))
def soft(c, t): return np.mean([[L[key(f"gemma3-12b{v}", c, t)] == s for s in SENTIMENTS] for v in ("", "@v2")], axis=0)
real = {c: [r["text"] for r in R[c] if not is_tag_only(r["text"])] for c in C}; RS = {c: np.array([soft(c, t) for t in real[c]]) for c in C}
# arms: {(model, arm): {campaign: [(seed, text)]}}
D = collections.defaultdict(lambda: {c: [] for c in C}); ex = {}; st = collections.defaultdict(list)
for r in load_calls(ROOT / "results")[0]:
    if r["status"] == "ok" and r["panel_size"] == 8:
        for x in r["agents"]:
            t = clean_text(x["text"])
            if x["action"] in ("comment", "reply") and t: D[r["model"], r["arm"]][r["campaign"]].append((r["seed"], t))
for f in (ROOT / "results").glob("real_*.jsonl"):
    for r in read_jsonl(f):
        t = clean_text(r["text"]); D[r["model"], r["arm"]][r["campaign"]].append((r["seed"], t)); st[r["model"], r["arm"]].append((r["state"], r["campaign"], t, r["exemplars"]))
js = lambda P, Q: float(np.mean([js_distance(P[c], Q[c]) for c in C]))
tgt = {c: RS[c].mean(0) for c in C}; loo = {c: np.mean([tgt[o] for o in C if o != c], 0) for c in C}; uni = {c: np.ones(3) / 3 for c in C}
gap = lambda P, Q: float(np.mean([abs(P[c][0] - Q[c][0]) for c in C]))
B = [({c: RS[c][rng.integers(0, len(RS[c]), len(RS[c]))].mean(0) for c in C}, {c: rng.integers(1, 21, 20) for c in C}) for _ in range(a.boot)]
def boots(S):
    by = {c: {s: np.array([v for q, v in S[c] if q == s]).reshape(-1, 3) for s in range(1, 21)} for c in C}; sm = {c: np.array([by[c][s].sum(0) for s in range(1, 21)]) for c in C}
    out = []
    for q, ix in B:
        P = {c: sm[c][ix[c] - 1].sum(0) + 1e-9 for c in C}; P = {c: v / v.sum() for c, v in P.items()}; out.append((js(P, q), gap(P, q)))
    return np.array(out)
from sentence_transformers import SentenceTransformer
M = SentenceTransformer("BAAI/bge-m3", device=a.device); M.max_seq_length = 256
cache = {}
def emb(ts):
    new = list(dict.fromkeys(t for t in ts if t not in cache))
    if new: cache.update(zip(new, M.encode(new, batch_size=64, normalize_embeddings=True, show_progress_bar=False)))
    return np.array([cache[t] for t in ts])
def auc(X, Y):
    Z = np.vstack([X, Y]); y = np.r_[np.zeros(len(X)), np.ones(len(Y))]
    return roc_auc_score(y, cross_val_predict(make_pipeline(StandardScaler(), LogisticRegression(C=0.01, max_iter=500)), Z, y, cv=StratifiedKFold(5, shuffle=True, random_state=0), method="decision_function"))
def vendi(X):
    w = np.linalg.eigvalsh(X @ X.T / len(X)); w = w[w > 1e-12]; return float(np.exp(-(w * np.log(w)).sum()))
def prdc(Xr, Xs, k=5):
    rad = NearestNeighbors(n_neighbors=k + 1).fit(Xr).kneighbors(Xr)[0][:, -1]; d = np.linalg.norm(Xr[:, None] - Xs[None], axis=2)
    return float((d.min(1) < rad).mean()), float((d < rad[:, None]).sum() / (k * len(Xs)))
ln = lambda ts: np.array([[len(t), len(t.split()), sum(not (ch.isalnum() or ch.isspace()) for ch in t)] for t in ts], float)
N = min(60, min(len(v) for A in D.values() for v in A.values())); print("texts per campaign in text metrics:", N)
def textm(get, reps=5):
    o = collections.defaultdict(list)
    for rep in range(reps):
        g = np.random.default_rng(rep)
        for c in C:
            rr = [real[c][i] for i in g.permutation(len(real[c]))[:N]]; s = get(c, g); Xr, Xs = emb(rr), emb(s); cov, den = prdc(Xr, Xs)
            for k, v in dict(c2st=auc(Xr, Xs), c2st_len=auc(ln(rr), ln(s)), vendi=vendi(Xs), coverage=cov, density=den, uniq=len(set(s)) / N, medlen=np.median([len(t) for t in s])).items(): o[k].append(v)
    return {k: float(np.mean(v)) for k, v in o.items()}
rows, BO = [], {}
perm = lambda P: float(np.mean([np.mean([js_distance(P[C[i]], tgt[C[j]]) for i, j in enumerate(q)]) <= js(P, tgt) + 1e-12 for q in itertools.permutations(range(5))]))
for k in sorted(D, key=str):
    S = {c: [(s, soft(c, t)) for s, t in D[k][c]] for c in C}; P = {c: np.mean([v for _, v in S[c]], 0) for c in C}; BO[k] = boots(S)
    row = dict(model=k[0], arm=k[1], n=sum(map(len, S.values())), neg=np.mean([P[c][0] for c in C]), neu=np.mean([P[c][1] for c in C]), pos=np.mean([P[c][2] for c in C]), neg_gap=gap(P, tgt), jsd=js(P, tgt), jsd_published=js(P, T),
               jsd_noGelato=float(np.mean([js_distance(P[c], tgt[c]) for c in C[1:]])), perm=perm(P), corr_neg=float(np.corrcoef([P[c][0] for c in C], [tgt[c][0] for c in C])[0, 1]), **{"neg_" + CAMPAIGN_EN[c][:3]: P[c][0] for c in C})
    row.update(textm(lambda c, g: [D[k][c][i][1] for i in g.permutation(len(D[k][c]))[:N]]))
    if st.get(k) and st[k][0][3]: row["copy"] = float(np.mean([t in e for _, _, t, e in st[k]]))
    rows.append(row); print(k, "done", flush=True)
for k in BO:
    r = next(x for x in rows if (x["model"], x["arm"]) == k); b = BO.get((k[0], "deedy8"), BO[("qwen3-8b", "deedy8")]); d = BO[k] - b
    r.update(djsd_lo=np.quantile(d[:, 0], .025), djsd_hi=np.quantile(d[:, 0], .975), dgap_lo=np.quantile(d[:, 1], .025), dgap_hi=np.quantile(d[:, 1], .975), base=("same" if (k[0], "deedy8") in BO else "qwen"))
for n, P in dict(REF_uniform=uni, REF_loo=loo, REF_published=T).items():
    rows.append(dict(model="ref", arm=n, neg=np.mean([P[c][0] for c in C]), neg_gap=gap(P, tgt), jsd=js(P, tgt), jsd_noGelato=float(np.mean([js_distance(P[c], tgt[c]) for c in C[1:]]))))
rows.append(dict(model="ref", arm="REAL", neg=np.mean([tgt[c][0] for c in C]), neu=np.mean([tgt[c][1] for c in C]), pos=np.mean([tgt[c][2] for c in C]), **{"neg_" + CAMPAIGN_EN[c][:3]: tgt[c][0] for c in C}, **textm(lambda c, g: [real[c][i] for i in np.random.default_rng(g.integers(1 << 30)).permutation(len(real[c]))[:N]])))
df = pd.DataFrame(rows); df.to_csv(ROOT / "results/goal_metrics.csv", index=False, encoding="utf-8-sig"); pd.set_option("display.width", 250, "display.max_columns", 50)
print(df[["model", "arm", "n", "neg", "neu", "pos", "neg_gap", "jsd", "djsd_lo", "djsd_hi", "jsd_published", "jsd_noGelato", "perm", "corr_neg"]].round(3).to_string()); print(df[["model", "arm", "c2st", "c2st_len", "vendi", "coverage", "density", "uniq", "medlen", "copy"] + [x for x in df if x.startswith("neg_") and x != "neg_gap"]].round(2).to_string())
for k in st:
    if st[k][0][0]:
        t = collections.defaultdict(list); [t[s].append(soft(c, x)) for s, c, x, _ in st[k]]; print("state->label", k, {s: np.mean(v, 0).round(2).tolist() for s, v in t.items()})
