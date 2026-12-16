"""Independent verification. PART A written before reading evaluate_real/final_select/persona_signal/goal_metrics."""
import json, hashlib, sys
from pathlib import Path
from collections import defaultdict
import numpy as np, pandas as pd
R = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(R / "scripts"))
from eval_common import load_real_comments, is_tag_only, clean_text, REAL_COMMENTS
S = ["negative", "neutral", "positive"]
rd = lambda p: [json.loads(l) for l in open(p, encoding="utf-8") if l.strip()]
LAB = {r["key"]: r["sentiment"] for r in rd(R / "results/labels.jsonl")}
MISS = defaultdict(int)
def lab(who, camp, text):
    s = LAB.get(hashlib.sha256("\x1f".join((who, camp, text)).encode()).hexdigest())
    if s is None: MISS[who] += 1; return np.full(3, np.nan)
    return np.array([s == k for k in S], float)
def ens(c, t): return (lab("gemma3-12b", c, t) + lab("gemma3-12b@v2", c, t)) / 2
def ind(c, t): return lab("qwen3-8b", c, t)
def jsd(p, q):
    p, q = np.asarray(p), np.asarray(q); m = (p + q) / 2
    with np.errstate(divide="ignore", invalid="ignore"):
        k = lambda a: np.nansum(np.where(a > 0, a * np.log2(a / m), 0), -1)
    return np.sqrt(np.maximum((k(p) + k(q)) / 2, 0))
rng = np.random.default_rng(20261216); B = 5000
MODELS = ["qwen3-8b", "gemma3-12b"]
pers = {p["idx"]: p for p in rd(R / "data/personas.jsonl")}
D = pd.DataFrame([r for m in MODELS for r in rd(R / f"results/real_final_{m}.jsonl")])
D["idx"] = D.campaign_index * 160 + (D.seed - 1) * 8 + D.slot
CAMPS = [D[D.campaign_index == i].campaign.iloc[0] for i in range(5)]
D["ct"] = D.text.map(clean_text)
for who, f in (("ens", ens), ("ind", ind)):
    L = np.array([f(c, t) for c, t in zip(D.campaign, D.ct)])
    for j, s in enumerate(S): D[f"{who}_{s}"] = L[:, j]
    D[f"{who}_val"] = L[:, 2] - L[:, 0]
for k, f in dict(age=lambda p: p["age"], edu=lambda p: p["education_level"], sex=lambda p: p["sex"]).items():
    D[k] = D.idx.map(lambda i: f(pers[i]))
real = {c: [r["text"] for r in v if not is_tag_only(r["text"])] for c, v in load_real_comments(REAL_COMMENTS).items()}

def real_mix(f): return {c: np.array([f(c, t) for t in real[c]]) for c in CAMPS}
def cube(m, arm, who):  # campaign x person x 3
    d = D[(D.model == m) & (D.arm == arm)].sort_values("idx")
    return d[[f"{who}_{s}" for s in S]].to_numpy().reshape(5, 160, 3)
def ci(x): return "[%.3f, %.3f]" % tuple(np.percentile(x, [2.5, 97.5]))
def ci2(pt, x):  # percentile and basic (reflected) interval; the latter offsets the upward bias of a resampled JSD
    a, b = np.percentile(x, [2.5, 97.5]); return "pct[%.3f, %.3f] basic[%.3f, %.3f]" % (a, b, 2 * pt - b, 2 * pt - a)

def part_a():
    print("personas:", len(pers), "distinct uuid:", len({p["uuid"] for p in pers.values()}))
    for who, f in (("ens", ens), ("ind", ind)):
        RM = real_mix(f); rm = np.array([np.nanmean(RM[c], 0) for c in CAMPS])
        print(f"\n##### labeller={who}; n real={[len(RM[c]) for c in CAMPS]}")
        print("real mix per campaign\n", rm.round(3), "\nreal neg share", rm[:, 0].mean().round(3))
        def refs(r):
            s = r.sum(-2, keepdims=True); return (jsd((s - r) / 4, r).mean(-1), jsd(np.full(3, 1/3), r).mean(-1))
        mo, un = refs(rm); print("ref mean-of-others %.4f uniform %.4f" % (mo, un))
        for m in MODELS:
            X = {a: cube(m, a, who) for a in ("E_persona", "E_random")}
            calls = {}
            for r in rd(R / f"results/calls_{m}.jsonl"):
                if r["arm"] == "deedy8" and r["status"] == "ok": calls[r["job_key"]] = r
            base = defaultdict(list)
            for r in calls.values():
                g = [f(r["campaign"], clean_text(a["text"])) for a in r["agents"] if a["action"] in ("comment", "reply") and clean_text(a.get("text"))]
                if g: base[r["campaign"]].append(np.array(g))
            b = np.array([np.nanmean(np.vstack(base[c]), 0) for c in CAMPS])
            print(f"-- {m}")
            print("  deedy8   neg %.3f JSD %.3f  n=%d" % (b[:, 0].mean(), jsd(b, rm).mean(), sum(len(g) for c in CAMPS for g in base[c])))
            for a in X: print(f"  {a} neg %.3f JSD %.4f" % (np.nanmean(X[a], (0, 1))[0], jsd(np.nanmean(X[a], 1), rm).mean()), "per campaign", jsd(np.nanmean(X[a], 1), rm).round(3))
            # bootstrap: people (paired across arms) within campaign; optionally real comments too
            for realboot in (False, True):
                ix = rng.integers(0, 160, (B, 5, 160)); rr = np.broadcast_to(rm, (B, 5, 3))
                if realboot:
                    rr = np.stack([np.stack([rng.multinomial(len(v), np.full(len(v), 1/len(v))) @ np.nan_to_num(v) / len(v) for _ in range(B)]) for v in (RM[c] for c in CAMPS)], 1)
                J = {a: jsd(np.nanmean(X[a][np.arange(5)[None, :, None], ix], 2), rr).mean(1) for a in X}
                mb, ub = refs(rr)
                pt = {a: jsd(np.nanmean(X[a], 1), rm).mean() for a in X}
                print("  boot real resampled" if realboot else "  boot people only",
                      "| pers-rand %+.4f %s" % (pt["E_persona"] - pt["E_random"], ci2(pt["E_persona"] - pt["E_random"], J["E_persona"] - J["E_random"])),
                      "| pers-meanoth %+.4f %s" % (pt["E_persona"] - mo, ci2(pt["E_persona"] - mo, J["E_persona"] - mb)),
                      "| pers-unif %+.4f %s" % (pt["E_persona"] - un, ci2(pt["E_persona"] - un, J["E_persona"] - ub)))
    print("\n##### claim 3: cross-model correlation, centred within campaign")
    for who in ("ens", "ind"):
        for a in ("E_persona", "E_random"):
            r, c = pair_corr(a, who); print(who, a, "r=%.3f" % r, c)
    print("\n##### claim 4: negative share by age")
    D["ageg"] = pd.cut(D.age, [0, 29, 44, 59, 200], labels=["18-29", "30-44", "45-59", "60+"])
    for who in ("ens", "ind"):
        print(who); print(D.pivot_table(index="ageg", columns=["arm", "model"], values=f"{who}_negative", observed=True).round(3).to_string())
    print(D[(D.arm == "E_persona") & (D.model == MODELS[0])].ageg.value_counts().to_dict())
    print("missing labels:", dict(MISS))

def wide(a, col, sub=None):
    d = D[(D.arm == a) & (sub if sub is not None else True)]
    return d.pivot(index="idx", columns="model", values=col)[MODELS].dropna()
def cen(w):
    return w - w.groupby(w.index // 160).transform("mean")
def pair_corr(a, who):
    w = cen(wide(a, f"{who}_val")); x = w.to_numpy(); n = len(x)
    bs = [np.corrcoef(x[rng.integers(0, n, n)].T)[0, 1] for _ in range(2000)]
    return np.corrcoef(x.T)[0, 1], ci(bs)

# ---------------- PART B (written after reading run_bridge*.py, final_select.py, DESIGN.md amendments 4-5c)
KS = ["relevance", "value", "trust", "access_difficulty"]; SG = np.array([1, 1, 1, -1]); camp = np.arange(800) // 160
def c5(x): return x - np.array([x[camp == k].mean() for k in range(5)])[camp]
def rr(x, y): return np.corrcoef(c5(x), c5(y))[0, 1]
def bootr(x, y):
    ix = rng.integers(0, len(x), (2000, len(x))); return ci([np.corrcoef(x[i], y[i])[0, 1] for i in ix])
def resid(y, X):
    X = np.column_stack([np.ones(len(y)), X]).astype(float); b = np.linalg.lstsq(X, y, rcond=None)[0]; return y - X @ b, np.linalg.matrix_rank(X)
def part_b():
    import difflib, re
    print("\n################ PART B")
    rs = {c: {r["text"] for r in v} for c, v in load_real_comments(REAL_COMMENTS).items()}
    pool = {m: {} for m in MODELS}
    for m in MODELS:
        for f in ("pool_bridge", "pool_bridge2"):
            for r in rd(R / f"results/{f}_{m}.jsonl"):
                i = r["campaign_index"] * 160 + (r["seed"] - 1) * 8 + r["slot"]; pool[m].setdefault(i, []).append(r)
    print("B1 leakage: exemplars (all pool drafts)")
    for m in MODELS:
        ex = [(r["campaign"], e) for v in pool[m].values() for r in v for e in r["exemplars"]]
        print(" ", m, "n", len(ex), "not in any other campaign:", sum(not any(e in rs[o] for o in CAMPS if o != c) for c, e in ex), "| string also occurs in held-out campaign: %.4f" % np.mean([e in rs[c] for c, e in ex]))
    print("B2 shared between models")
    key8 = lambda r: r["job_key"].replace("|qwen3-8b|", "|").replace("|gemma3-12b|", "|")
    q = {key8(r): r for v in pool[MODELS[0]].values() for r in v}; g = {key8(r): r for v in pool[MODELS[1]].values() for r in v}
    print("  identical exemplar list, same person+draft: %.3f ; identical trigger: %.3f" % (np.mean([q[k]["exemplars"] == g[k]["exemplars"] for k in q]), np.mean([q[k]["trigger"] == g[k]["trigger"] for k in q])))
    sel = {(m, a): D[(D.model == m) & (D.arm == a)].sort_values("idx").reset_index(drop=True) for m in MODELS for a in ("E_persona", "E_random")}
    for a in ("E_persona", "E_random"):
        x, y = sel[MODELS[0], a], sel[MODELS[1], a]; same = np.array([key8(u) == key8(v) for u, v in zip(x.to_dict("records"), y.to_dict("records"))])
        print("  %s: both models use the same draft slot (hence same exemplars) %.3f; same commanded state %.3f" % (a, same.mean(), (x.state == y.state).mean()))
        for who in ("ens", "ind"):
            print("    %s r excluding same-slot pairs (conditions on a collider; compare arms only): %.3f (n=%d)" % (who, np.corrcoef(c5(x[f"{who}_val"].to_numpy())[~same], c5(y[f"{who}_val"].to_numpy())[~same])[0, 1], (~same).sum()))
    # text-level agreement for a FIXED commanded state (same persona, same exemplars, no selection)
    val = {(m, who): np.array([[f(r["campaign"], clean_text(r["text"])) @ [-1, 0, 1] for r in sorted(pool[m][i], key=key8)] for i in range(800)]) for m in MODELS for who, f in (("ens", ens), ("ind", ind))}
    names = [key8(r).split("|")[0] + ":" + r["state"] for r in sorted(pool[MODELS[0]][0], key=key8)]
    for who in ("ens", "ind"): print("  r at fixed draft slot,", who, {n + str(k): round(rr(val[MODELS[0], who][:, k], val[MODELS[1], who][:, k]), 3) for k, n in enumerate(names)})
    print("B3 does the signal pass only through the assigned target state?")
    sc, tgt = {}, {}
    RM = np.array([np.mean([ens(c, t) for t in real[c]], 0) for c in CAMPS])
    for m in MODELS:
        M = np.zeros((800, 5, 4))
        for r in rd(R / f"results/appraisal_{m}.jsonl"):
            if r["who"] == "th": M[r["idx"], 0] = [r[k] for k in KS]
        for r in rd(R / f"results/appraisal_rep_{m}.jsonl"): M[r["idx"], r["rep"] + 1] = [r[k] for k in KS]
        sc[m] = c5((M.mean(1) * SG).sum(1)); w = np.zeros(800, int)
        for c in range(5):
            t = RM[[k for k in range(5) if k != c]].mean(0); z = sc[m][camp == c] / sc[m].std(); lo, hi = np.quantile(z, [t[0], t[0] + t[1]]); w[camp == c] = np.where(z < lo, 0, np.where(z < hi, 1, 2))
        tgt[m] = w; s = sel[m, "E_persona"]; V = lambda who: s[[f"{who}_{x}" for x in S]].to_numpy()[np.arange(800), w].mean()
        print("  %s rebuilt target state: selected text has that label: gemma ensemble %.3f, qwen labeller %.3f" % (m, V("ens"), V("ind")))
    print("  r appraisal score %.3f; r rebuilt target state %.3f" % (rr(sc[MODELS[0]], sc[MODELS[1]]), rr(tgt[MODELS[0]].astype(float), tgt[MODELS[1]].astype(float))))
    for who in ("ens", "ind"):
        x = sel[MODELS[0], "E_persona"][f"{who}_val"].to_numpy(); y = sel[MODELS[1], "E_persona"][f"{who}_val"].to_numpy(); out = []
        for _ in range(500):  # swap each model's comments between different people holding the same target state
            z = y.copy()
            for c in range(5):
                for k in range(3):
                    j = np.where((camp == c) & (tgt[MODELS[1]] == k))[0]; z[j] = y[rng.permutation(j)]
            out.append(rr(x, z))
        print("  %s r %.3f ; after swapping Gemma texts among people with the same target: %.3f %s" % (who, rr(x, y), np.mean(out), ci(out)))
    print("B4 demographics")
    dm = pd.DataFrame({"age": [pers[i]["age"] for i in range(800)], "edu": [pers[i]["education_level"] for i in range(800)], "sex": [pers[i]["sex"] for i in range(800)], "c": camp})
    dm["ag"] = pd.cut(dm.age, [0, 29, 44, 59, 200], labels=False)
    du = lambda *k: pd.get_dummies(dm[list(k)].astype(str), drop_first=True).to_numpy(float)
    inter = lambda X: np.column_stack([X * (camp == k)[:, None] for k in range(5)])
    sets = {"none": None, "60+ flag": (dm.ag == 3).to_numpy(float)[:, None], "age group": du("ag"), "age group+edu+sex": du("ag", "edu", "sex"),
            "age group x campaign": inter(du("ag")), "(age group+edu+sex) x campaign": inter(du("ag", "edu", "sex"))}
    ys = {"appraisal score": [sc[m] for m in MODELS]}
    for who in ("ens", "ind"): ys[f"comment {who}"] = [c5(sel[m, "E_persona"][f"{who}_val"].to_numpy()) for m in MODELS]
    for n, (x, y) in ys.items():
        c0 = np.cov(x, y)[0, 1]
        for k, X in sets.items():
            if X is None: a, b, rk = c5(x), c5(y), 5
            else:
                Z = np.column_stack([du("c"), X]); (a, rk), (b, _) = resid(x, Z), resid(y, Z)
            print("  %-16s controls %-32s r=%.3f %s  R2 qwen/gemma %.2f/%.2f  covariance explained %.0f%%" % (n, k, np.corrcoef(a, b)[0, 1], bootr(a, b), 1 - a.var() / x.var(), 1 - b.var() / y.var(), 100 * (1 - np.cov(a, b)[0, 1] * 799 / (800 - rk) / c0)))
    e = {m: sel[m, "E_persona"] for m in MODELS}
    for m in MODELS: print("  neg share 60+ minus others by campaign", m, [round(e[m].ens_negative[(camp == c) & (dm.ag == 3)].mean() - e[m].ens_negative[(camp == c) & (dm.ag < 3)].mean(), 2) for c in range(5)])
    print("  share of all negative comments written by 60+:", {m: round(e[m].ens_negative[dm.ag == 3].sum() / e[m].ens_negative.sum(), 2) for m in MODELS}, "people 60+ %.2f" % (dm.ag == 3).mean())
    print("  negative share by campaign, E_persona:", {m: e[m].groupby("campaign_index").ens_negative.mean().round(3).tolist() for m in MODELS}, "real", RM[:, 0].round(3), "r", [round(np.corrcoef(e[m].groupby("campaign_index").ens_negative.mean(), RM[:, 0])[0, 1], 2) for m in MODELS])
    print("B4b what else carries the agreement? (Thai location is written by Gemma during localisation, not by Nemotron)")
    th = [pers[i]["render"]["th"] for i in range(800)]; bkk = np.array([bool(re.search("กรุงเทพ", t)) for t in th], float); small = np.array([bool(re.search("เมืองเล็ก|ชนบท|หมู่บ้าน|ตำบล|อำเภอ", t)) for t in th], float)
    print("  Thai text says Bangkok %.2f, small town/rural %.2f" % (bkk.mean(), small.mean()))
    Z = np.column_stack([du("c"), inter(du("ag", "edu", "sex"))]); Z2 = np.column_stack([Z, inter(np.column_stack([bkk, small]))])
    for n, (x, y) in ys.items():
        for lab_, zz in (("location only", np.column_stack([du("c"), inter(np.column_stack([bkk, small]))])), ("demographics x campaign + location x campaign", Z2)):
            a, b = resid(x, zz)[0], resid(y, zz)[0]; print("  %-16s controls %-46s r=%.3f %s" % (n, lab_, np.corrcoef(a, b)[0, 1], bootr(a, b)))
    for k in range(4):
        v = []
        for m in MODELS:
            M = np.zeros(800)
            for r in rd(R / f"results/appraisal_rep_{m}.jsonl"): M[r["idx"]] += r[KS[k]] / 4
            v.append(M)
        print("   appraisal item", KS[k], "cross-model r %.3f" % rr(*v))
    print("  ages 60+ who write in negative by campaign etc. have no real-world counterpart in the data: crawled comments have fields", sorted(rd(REAL_COMMENTS)[0]["comments"][0].keys()))
    print("B5 copying (final arms)")
    nz = lambda t: re.sub(r"[\W_]+", "", t).lower()
    allr = {nz(t) for v in rs.values() for t in v if len(nz(t)) >= 8}
    for (m, a), s in sel.items():
        lc = []
        for t, ex in zip(s.ct, s.exemplars):
            best = 0
            for e_ in ex:
                k = difflib.SequenceMatcher(None, nz(t), nz(e_), autojunk=False).find_longest_match().size; best = max(best, k)
            lc.append((best, best / max(1, len(nz(t)))))
        lc = np.array(lc)
        print("  %s %s exact own exemplar %d; normalised (>=8 chars) equal to own exemplar %d; equal to any real comment %d; shared run >=15 chars %.3f; run covers >=50%% of text (len>=8) %.3f" % (m, a, sum(t in ex for t, ex in zip(s.text, s.exemplars)), sum(len(nz(t)) >= 8 and nz(t) in map(nz, ex) for t, ex in zip(s.ct, s.exemplars)), sum(nz(t) in allr for t in s.ct), (lc[:, 0] >= 15).mean(), ((lc[:, 1] >= .5) & (lc[:, 0] >= 8)).mean()))
    print("  missing labels:", dict(MISS))

if __name__ == "__main__":
    part_a()
    if "part_b" in globals(): part_b()
