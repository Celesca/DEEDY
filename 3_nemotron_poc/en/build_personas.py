"""1,600 new US adults (160 per ad), same source, filter and shuffle as scripts/build_personas.py, taken after the first 800."""
import json, sys
import numpy as np
sys.path.insert(0, 'scripts')
from build_personas import ROOT, SEED, MIN_AGE, N, load_downloaded, us_line
p = load_downloaded(); a = p[p.age >= MIN_AGE].sort_values("uuid", kind="stable").reset_index(drop=True)
o = np.random.default_rng(SEED).permutation(len(a)); s = a.iloc[o[N:N + 1600]]
old = {json.loads(l)["uuid"] for l in open(ROOT / "data/personas.jsonl", encoding="utf-8")}
assert set(a.iloc[o[:N]].uuid) == old and not old & set(s.uuid)
with open(ROOT / "en/data/personas.jsonl", "w", encoding="utf-8", newline="\n") as f:
    for i, (_, r) in enumerate(s.iterrows()): f.write(json.dumps(dict(idx=i, ad=i // 160, uuid=r.uuid, sex=r.sex, age=int(r.age), education_level=r.education_level, occupation=r.occupation, state=r.state, us=us_line(r)), ensure_ascii=False) + "\n")
print(len(s), s.age.describe().round(1).to_dict())
