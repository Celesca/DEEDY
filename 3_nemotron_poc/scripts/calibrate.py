"""Amendment 3 step 2: pick one draft per person so that the expected label mix equals the mean of the OTHER four campaigns."""
import collections, json, random, sys
import numpy as np
from scipy.optimize import minimize
sys.path.insert(0, 'scripts')
from eval_common import *
from label_text import load_labels, key
L = load_labels(); soft = lambda c, t: np.mean([[L[key(f"gemma3-12b{v}", c, t)] == s for s in SENTIMENTS] for v in ("", "@v2")], axis=0)
real = {c: np.mean([soft(c, r["text"]) for r in rs if not is_tag_only(r["text"])], 0) for c, rs in load_real_comments(REAL_COMMENTS).items()}; C = list(real)
for f in sorted((ROOT / "results").glob("pool_*.jsonl")):
    if "bridge2" in f.name: continue
    rows = list(read_jsonl(f)); out = []; by = collections.defaultdict(dict)
    for r in rows: r["soft"] = soft(r["campaign"], clean_text(r["text"])); by[r["arm"], r["campaign"], r["seed"], r["slot"]][r["state"]] = r
    for arm in sorted({r["arm"] for r in rows}):
        for c in C:
            M = np.array([np.mean([r["soft"] for r in rows if r["arm"] == arm and r["campaign"] != c and r["state"] == s], 0) for s in SENTIMENTS]); t = np.mean([real[o] for o in C if o != c], 0)
            w = minimize(lambda w: ((w @ M - t) ** 2).sum(), np.ones(3) / 3, bounds=[(0, 1)] * 3, constraints={"type": "eq", "fun": lambda w: w.sum() - 1}).x
            print(f.stem, arm, c[:10], "w", w.round(2), "target", t.round(2), "expected", (w @ M).round(2))
            for (a, cc, s, k), d in by.items():
                if a == arm and cc == c:
                    r = dict(d[random.Random(stable_seed("pick", c, s, k)).choices(SENTIMENTS, np.clip(w, 0, 1))[0]]); r.pop("soft"); out.append(r)
    g = ROOT / "results" / f.name.replace("pool_", "real_cal_"); g.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in out), encoding="utf-8")
