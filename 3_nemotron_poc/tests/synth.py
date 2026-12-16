"""Synthetic data with known properties (no model, no GPU)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from eval_common import SENTIMENTS, TARGET_CSV, load_targets  # noqa: E402

TARGETS = load_targets(TARGET_CSV)
CAMPAIGNS = list(TARGETS)
T = np.array([TARGETS[c] for c in CAMPAIGNS])


def draw_counts(rng, probs, n_seeds=20, panel=8, conc=None, shared=None, quota=False):
    """probs[campaign,3] -> counts[campaign,seed,3].
    conc: Dirichlet concentration (small = agents in one call resemble each other); shared: gamma noise shared
    across arms, which creates the pairing correlation; quota: under-dispersed panels (systematic rounding)."""
    C = len(probs)
    out = np.zeros((C, n_seeds, 3), int)
    for c in range(C):
        for s in range(n_seeds):
            p = np.asarray(probs[c], float)
            if conc is not None:
                u = shared[c, s] if shared is not None else rng.random(3)
                from scipy.stats import gamma
                g = gamma.ppf(u, np.maximum(p * conc, 1e-9)); p = g / g.sum() if g.sum() > 0 else p
            if quota:
                base = np.floor(p * panel).astype(int)
                rest = panel - base.sum()
                frac = p * panel - base
                if rest:
                    base[rng.choice(3, size=rest, replace=False, p=frac / frac.sum())] += 1
                out[c, s] = base
            else:
                out[c, s] = rng.multinomial(panel, p)
    return out


ATT = ("skeptical", "indifferent", "favourable")
TEXTS = {
    "negative": ["แพงไปนะ ไม่คุ้มเลย", "เงื่อนไขเยอะเกินไป ไม่เอาดีกว่า", "ดูไม่น่าเชื่อถือเท่าไหร่"],
    "neutral": ["มีสาขาไหนบ้างคะ", "โปรนี้ถึงวันไหนครับ", "ต้องลงทะเบียนก่อนไหม"],
    "positive": ["น่าสนใจมากค่ะ เดี๋ยวไปลอง", "คุ้มมาก ชวนเพื่อนไปแน่นอน", "ชอบเลย รอมานานแล้ว"],
}
TAILS = ["", " จริงๆ", " 555", " นะคะ", " ครับ", " เดี๋ยวบอกที่บ้าน", " อยู่ต่างจังหวัด", " เห็นเพื่อนแชร์มา", " 😂", " อิอิ"]


def write_calls(path, model, arm_probs, seeds=20, rng=None, panel=8, echo=0.0, action_p=(.2, .2, .1, .4, .1),
                drop=(), us_leak=0.0):
    """arm_probs: {arm: probs[campaign,3]}. Arms ending in _att get a uniform attitude shared across arms;
    with probability `echo` the sentiment equals that attitude."""
    rng = rng or np.random.default_rng(0)
    att = rng.integers(0, 3, size=(len(CAMPAIGNS), seeds, panel))
    actions = ("silence", "like", "share", "comment", "reply")
    with Path(path).open("w", encoding="utf-8") as fh:
        for arm, probs in arm_probs.items():
            for c, name in enumerate(CAMPAIGNS):
                for s in range(seeds):
                    key = f"{arm}|{model}|{name}|{s + 1}"
                    if (arm, c, s + 1) in drop:
                        fh.write(json.dumps({"job_key": key, "status": "error", "arm": arm, "model": model,
                                             "campaign": name, "campaign_index": c, "seed": s + 1, "attempts": 5}) + "\n")
                        continue
                    agents = []
                    for k in range(panel):
                        a = int(att[c, s, k]) if arm.endswith("_att") else None
                        lab = SENTIMENTS[a if a is not None and rng.random() < echo else rng.choice(3, p=np.asarray(probs[c]) / np.sum(probs[c]))]
                        act = actions[rng.choice(5, p=action_p)]
                        text = "" if act in ("silence", "like") else TEXTS[lab][rng.integers(3)] + TAILS[rng.integers(len(TAILS))]
                        if text and arm.startswith("nemo_us") and rng.random() < us_leak:
                            text += " ที่เท็กซัสราคา $5"
                        agents.append({"agent_id": str(k + 1), "persona": "", "action": act, "text": text, "sentiment": lab,
                                       "stance": "x", "narrative": "x", "rationale_summary": "x", "confidence": "low",
                                       "schema_valid": True, "slot": k,
                                       "persona_given": f"p{k}" if arm.startswith("deedy8") else ("generic" if arm == "none" else f"{arm.replace('_att', '')}-{c}-{s}-{k}"),
                                       "attitude": ATT[a] if a is not None else None})
                    fh.write(json.dumps({"job_key": key, "status": "ok", "arm": arm, "model": model, "campaign": name,
                                         "campaign_index": c, "seed": s + 1, "panel_size": panel,
                                         "attempts": int(1 + (rng.random() < .1)), "attempt_errors": [],
                                         "agents": agents}, ensure_ascii=False) + "\n")
