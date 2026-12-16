"""Labeller agreement vs (a) blinded hand labels n=150, (b) the repo's GLM labels of real comments. Usage: validate_labeller.py <labeller>..."""
import csv, json, sys
import numpy as np
from sklearn.metrics import cohen_kappa_score, confusion_matrix
sys.path.insert(0, 'scripts')
from eval_common import *
from label_text import load_labels, key
L = load_labels(); S = list(SENTIMENTS)
h = {r['id']: r for r in csv.DictReader(open('results/handcheck_labels.csv', encoding='utf-8-sig'))}
hs = list(csv.DictReader(open('results/handcheck_sample.csv', encoding='utf-8-sig')))
R = load_real_comments(REAL_COMMENTS); loc = {r['locator_sha256']: (c, r['text']) for c, rs in R.items() for r in rs}
glm = {}
for p in read_jsonl(REPO / 'result/llm_judge_exp45_calls.jsonl'):
    s = p['scores']['real']; v = s.get('sentiment') if isinstance(s, dict) else None
    if v in S and p['real_locator_sha256'] in loc: glm.setdefault(p['real_locator_sha256'], []).append(v)
glm = {k: v[0] for k, v in glm.items() if len(set(v)) == 1}
glm = {k: v for k, v in glm.items() if not is_tag_only(loc[k][1])}
def rep(name, a, b):
    print(f"{name}: n={len(a)} acc={np.mean(np.array(a)==np.array(b)):.2f} kappa={cohen_kappa_score(a,b):.2f} ref-shares={[round(a.count(s)/len(a),2) for s in S]} labeller-shares={[round(b.count(s)/len(b),2) for s in S]}"); print(confusion_matrix(a, b, labels=S).tolist())
for lab in sys.argv[1:]:
    g = lambda c, t: L[key(lab, c, t)]
    rep(lab + ' vs hand', [h[r['id']]['sentiment'] for r in hs], [g(r['campaign'], r['text']) for r in hs])
    hi = [r for r in hs if h[r['id']]['confidence'] == 'high']; rep(lab + ' vs hand(high conf)', [h[r['id']]['sentiment'] for r in hi], [g(r['campaign'], r['text']) for r in hi])
    if glm: rep(lab + ' vs GLM(order-consistent, no tags)', list(glm.values()), [g(*loc[k]) for k in glm])
inv = {v[1]: k for k, v in loc.items()}; m = [(h[r['id']]['sentiment'], glm[inv[r['text']]]) for r in hs if inv[r['text']] in glm]
if m: rep('GLM vs hand', [x[0] for x in m], [x[1] for x in m])
