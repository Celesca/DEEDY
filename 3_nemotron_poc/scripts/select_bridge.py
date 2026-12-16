"""Same drafts as D_random (calibrate.py), but the STATE is chosen by the persona's appraisal score. D_persona keeps campaign differences; D_persona_c removes them. Noise is independent per model."""
import json, sys
import numpy as np
from scipy.optimize import minimize
sys.path.insert(0, 'scripts')
from eval_common import *
from label_text import load_labels, key
L = load_labels(); soft = lambda c, t: np.mean([[L[key(f"gemma3-12b{v}", c, t)] == s for s in SENTIMENTS] for v in ("", "@v2")], axis=0)
RC = load_real_comments(REAL_COMMENTS); from experiments.run_llm_exp45 import load_scenarios
C = [s.name for s in load_scenarios(REPO / "experiments/exp45_scenarios.json")]; real = np.array([np.mean([soft(c, r["text"]) for r in RC[c] if not is_tag_only(r["text"])], 0) for c in C])
for m in sys.argv[1:]:
    A = {r["idx"]: r for r in read_jsonl(ROOT / f"results/appraisal_{m}.jsonl") if r["who"] == "th"}
    X = np.array([A[i]["relevance"] + A[i]["value"] + A[i]["trust"] - A[i]["hassle"] - A[i]["access_difficulty"] for i in range(800)], float).reshape(5, 160)
    P = {}; 
    for r in read_jsonl(ROOT / f"results/pool_bridge_{m}.jsonl"): P[r["campaign_index"], (r["seed"] - 1) * 8 + r["slot"], r["state"]] = r
    SM = np.array([[np.mean([soft(C[c], clean_text(P[c, n, s]["text"])) for n in range(160)], 0) for s in SENTIMENTS] for c in range(5)]); nz = np.random.default_rng(stable_seed("noise", m) % 2**32).normal(size=(5, 160)); out = []
    print(m, "appraisal mean by campaign", X.mean(1).round(2), "real neg", real[:, 0].round(2), "r(appraisal, real neg)", np.corrcoef(X.mean(1), real[:, 0])[0, 1].round(2))
    for arm in ("D_persona", "D_persona_c"):
        for c in range(5):
            o = [k for k in range(5) if k != c]; Y = X - X.mean(1, keepdims=True) if arm.endswith("_c") else X; Z = (Y - Y[o].mean()) / Y[o].std() + nz; M = SM[o].mean(0); t = real[o].mean(0)
            q = minimize(lambda v: ((v @ M - t) ** 2).sum(), np.ones(3) / 3, bounds=[(0, 1)] * 3, constraints={"type": "eq", "fun": lambda v: v.sum() - 1}).x; lo, hi = np.quantile(Z[o], [min(1, q[0]), min(1, q[0] + q[1])])
            for n in range(160):
                s = "negative" if Z[c, n] < lo else "neutral" if Z[c, n] < hi else "positive"; out.append({**P[c, n, s], "arm": arm})
    (ROOT / f"results/real_sel_{m}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in out), encoding="utf-8")
