"""Preliminary look: all-agent SELF-DECLARED sentiment vs the PUBLISHED target (the secondary metric; not the primary one in DESIGN.md Amendment 1)."""
import json,sys,collections,itertools
from pathlib import Path
import numpy as np
R=Path(__file__).resolve().parents[1]; sys.path.insert(0,str(R.parent/'MiroFish_App'))
from experiments.run_llm_exp45 import load_targets, js_distance, SENTIMENTS
T=load_targets(R.parent/'1_data-prep/apify/data/campaign_sentiment_summary.csv'); C=list(T)
rows={}
for l in open(sys.argv[1],encoding='utf-8'):
    r=json.loads(l)
    if r['status']=='ok': rows[r['arm'],r['campaign'],r['seed']]=[[sum(a['sentiment']==s for a in r['agents']) for s in SENTIMENTS],r]
arms=list(dict.fromkeys(k[0] for k in rows)); S=sorted({k[2] for k in rows})
X={a:np.array([[rows[a,c,s][0] for s in S] for c in C],float) for a in arms}
score=lambda P:np.array([js_distance(T[c],P[i]) for i,c in enumerate(C)])
g=np.random.default_rng(0); B=[g.integers(0,len(S),(5,len(S))) for _ in range(3000)]
boot=lambda a:np.array([score(np.array([X[a][i][b[i]].sum(0) for i in range(5)])) .mean() for b in B])
bb={a:boot(a) for a in arms}
print('refs: uniform',round(np.mean([js_distance(T[c],(1,1,1)) for c in C]),3),'LOO',round(np.mean([js_distance(T[c],np.mean([T[o] for o in C if o!=c],0)) for c in C]),3))
for a in arms:
    P=X[a].sum(1); sc=score(P); m=P.sum(0)/P.sum(); d=bb[a]-bb['deedy8']
    perm=np.mean([np.mean([js_distance(T[C[j]],P[i]) for i,j in enumerate(p)])<=sc.mean()+1e-12 for p in itertools.permutations(range(5))])
    call=np.mean([js_distance(T[c],X[a][i][k]) for i,c in enumerate(C) for k in range(len(S))])
    act=collections.Counter(x['action'] for k,v in rows.items() if k[0]==a for x in v[1]['agents']); tx=[x['text'] for k,v in rows.items() if k[0]==a for x in v[1]['agents'] if x['text']]
    print(f"{a:12s} JSD {sc.mean():.3f} percall {call:.3f} neg/neu/pos {m.round(3)} vs deedy8 {sc.mean()-score(X['deedy8'].sum(1)).mean():+.3f} CI[{np.quantile(d,.025):+.3f},{np.quantile(d,.975):+.3f}] better {int((sc<score(X['deedy8'].sum(1))).sum())}/5 perm {perm:.2f} silence {act['silence']/sum(act.values()):.2f} uniq_text {len(set(tx))}/{len(tx)}")
for a in arms:
    t=collections.defaultdict(collections.Counter)
    for k,v in rows.items():
        if k[0]==a:
            for x in v[1]['agents']: t[x['attitude']][x['sentiment']]+=1
    if None not in t: print(a,{k:dict(v) for k,v in t.items()})
