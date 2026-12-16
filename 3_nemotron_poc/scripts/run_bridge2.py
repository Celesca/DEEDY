"""Amendment 4: Persona -> Appraisal -> State -> Comment. Usage: run_bridge.py <served model>"""
import json, random, sys, time
from concurrent.futures import ThreadPoolExecutor
import numpy as np, requests
from scipy.optimize import minimize
sys.path.insert(0, 'scripts')
from run_real import SYS, STATE, NEU
from eval_common import *
from label_text import load_labels, key
from experiments.run_llm_exp45 import load_scenarios
m = sys.argv[1]; K = ["relevance", "value", "trust", "hassle", "access_difficulty"]; sc = load_scenarios(REPO / "experiments/exp45_scenarios.json"); C = [s.name for s in sc]
per = {r["idx"]: r for r in read_jsonl(ROOT / "data/personas.jsonl")}; L = load_labels()
soft = lambda c, t: np.mean([[L[key(f"gemma3-12b{v}", c, t)] == s for s in SENTIMENTS] for v in ("", "@v2")], axis=0)
RC = {c: [r["text"] for r in rs if not is_tag_only(r["text"])] for c, rs in load_real_comments(REAL_COMMENTS).items()}; real = {c: np.mean([soft(c, t) for t in RC[c]], 0) for c in C}
vp = {c: {z: [t for t in RC[c] if len(t) <= 160 and "[" not in t and L[key("gemma3-12b", c, t)] == L[key("gemma3-12b@v2", c, t)] == z] for z in SENTIMENTS} for c in C}
S = requests.Session(); S.mount("http://", requests.adapters.HTTPAdapter(pool_maxsize=64))
def chat(sys_, u, seed, **kw):
    b = {"model": m, "seed": seed % 2**31, "messages": [{"role": "system", "content": sys_}, {"role": "user", "content": u}], **kw}
    if "qwen" in m: b["chat_template_kwargs"] = {"enable_thinking": False}
    r = S.post("http://localhost:8000/v1/chat/completions", json=b, timeout=300); r.raise_for_status(); return r.json()["choices"][0]
ASYS = """You are a consumer researcher. Judge how ONE specific person would realistically see a campaign, given their age, income implied by occupation and education, habits, location and temperament. Be discriminating: use the whole 1-5 scale, most campaigns do not suit most people, and different people must get different scores.
relevance: how much this matters to this person. value: how worth the money/effort it is for them. trust: how far they would believe the offer. hassle: how burdensome the conditions are for them. access_difficulty: how hard it is for them to actually get or use it.
dislike: the most likely specific thing that would annoy THIS person (short Thai phrase). like: the most likely specific thing that would appeal to THIS person (short Thai phrase). Do not invent facts about the campaign."""
SCH = {"type": "object", "properties": {**{k: {"type": "integer", "minimum": 1, "maximum": 5} for k in K}, "dislike": {"type": "string", "maxLength": 120}, "like": {"type": "string", "maxLength": 120}}, "required": K + ["dislike", "like"], "additionalProperties": False}
t0 = time.time(); ap = ROOT / f"results/appraisal_{m}.jsonl"
if not ap.exists():
    def A(j):
        w, i = j; s = sc[i // 160]
        for k in range(4):
            try: v = json.loads(chat(ASYS, f"Person: {per[i]['render'][w]}\n\nCampaign: {s.name}\n{s.baseline_message}\nDetails: {json.dumps(s.scenario_details, ensure_ascii=False, sort_keys=True)}", stable_seed(w, i, k), temperature=0.3, max_tokens=400, structured_outputs={"json": SCH})["message"]["content"]); return {"who": w, "idx": i, **v}
            except json.JSONDecodeError: pass
        raise RuntimeError(j)
    with ThreadPoolExecutor(64) as ex: rs = list(ex.map(A, [(w, i) for w in ("th",) for i in range(800)]))
    ap.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rs), encoding="utf-8")
A = {(r["who"], r["idx"]): r for r in read_jsonl(ap)}; print("appraised", round(time.time() - t0), "s")
rp = ROOT / f"results/appraisal_rep_{m}.jsonl"
if not rp.exists():
    SC2 = {"type": "object", "properties": {k: SCH["properties"][k] for k in K}, "required": K, "additionalProperties": False}; AS2 = ASYS.split("dislike:")[0] + "Return only the five scores."
    def A2(j):
        i, k = j; s = sc[i // 160]
        return {"idx": i, "rep": k, **json.loads(chat(AS2, f"Person: {per[i]['render']['th']}\n\nCampaign: {s.name}\n{s.baseline_message}\nDetails: {json.dumps(s.scenario_details, ensure_ascii=False, sort_keys=True)}", stable_seed("rep", i, k), temperature=0.7, max_tokens=120, structured_outputs={"json": SC2})["message"]["content"])}
    with ThreadPoolExecutor(64) as ex: rs = list(ex.map(A2, [(i, k) for i in range(800) for k in range(4)]))
    rp.write_text("".join(json.dumps(r) + "\n" for r in rs), encoding="utf-8"); print("repeat appraisals", round(time.time() - t0), "s", flush=True)
NEU2 = ["อยากถามเรื่องที่คนแบบคุณสงสัยจริงๆ ถามตรงๆ ไม่ได้บ่น", "อยากบอกข้อมูลหรือตอบคนอื่นในคอมเมนต์ แบบกลางๆ", "นึกถึงเพื่อนหรือคนในบ้าน เลยชวนหรือบอกต่อสั้นๆ"]
jobs = []
for ci, c in enumerate(C):  # Amendment 5b: five extra drafts per person
    s = sc[ci]
    for n in range(160):
        i = ci * 160 + n; a = A["th", i]
        for d, st in enumerate(["negative", "neutral", "neutral", "neutral", "positive"]):
            g = random.Random(stable_seed("B2", i, d)); why = a["dislike"] if st == "negative" else a["like"] if st == "positive" else NEU2[d - 1]; ex = [g.choice(vp[o][st]) for o in C if o != c for _ in range(3)]; g.shuffle(ex); feel = STATE[st][0] if st != "neutral" else "ไม่ได้รู้สึกบวกหรือลบ"
            u = f"โพสต์ของแคมเปญ {c}:\n{s.baseline_message}\n\nรายละเอียด: {json.dumps(s.scenario_details, ensure_ascii=False, sort_keys=True)}\n\nตัวตนของคุณ: {per[i]['render']['th']}\nความรู้สึกตอนเห็นโพสต์: {feel} เพราะ{why}\n\nตัวอย่างสำนวนคอมเมนต์จริงจากโพสต์ของแคมเปญอื่น (ดูแค่น้ำเสียงและความยาว ห้ามลอกเนื้อหา):\n" + "\n".join("- " + e for e in ex) + "\n\nคอมเมนต์ของคุณ:"
            if st == "neutral": u = u.replace(f"{feel} เพราะ{why}", f"{feel} แค่{why}")
            jobs.append((dict(job_key=f"D2|{m}|{i}|{d}", arm="D2", model=m, campaign=c, campaign_index=ci, seed=n // 8 + 1, slot=n % 8, state=st, trigger=why, exemplars=ex), u))
def G(j):
    r, u = j
    for k in range(5):
        c = chat(SYS, u, stable_seed(r["job_key"], k), temperature=1.0, max_tokens=200); t = " ".join(c["message"]["content"].split()).strip('"“” ')
        if t and c["finish_reason"] == "stop" and t not in r["exemplars"]: break
    return {**r, "text": t, "attempts": k + 1}
with ThreadPoolExecutor(64) as ex: rs = list(ex.map(G, jobs))
(ROOT / f"results/pool_bridge2_{m}.jsonl").write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rs), encoding="utf-8"); print("done", len(rs), round(time.time() - t0), "s")
