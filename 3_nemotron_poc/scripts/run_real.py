"""R-arms (DESIGN.md Amendment 2): one short comment per agent, hybrid stochastic state + LLM. Held-out campaign never enters a prompt."""
import argparse, itertools, json, random, re, sys, time
from concurrent.futures import ThreadPoolExecutor
import requests
sys.path.insert(0, 'scripts')
from eval_common import *
from label_text import load_labels, key
from experiments.run_llm_exp45 import load_scenarios, PERSONAS

ARMS = {"R_base": ("th", 0, 0), "R_state": ("th", 1, 0), "R_style": ("th", 0, 1), "R_full": ("th", 1, 1),
        "R_full_none": ("none", 1, 1), "R_full_deedy": ("deedy", 1, 1), "R_full_us": ("us", 1, 1)}
POOL = {"C_th": "th", "C_us": "us", "C_none": "none"}  # Amendment 3: three drafts per person, state-matched exemplars
NEG = ["รู้สึกว่าราคาไม่คุ้มกับของที่ได้", "เงื่อนไขจุกจิกหรือยุ่งยากเกินไป", "เคยเจอประสบการณ์ไม่ดีกับแบรนด์หรือโครงการแนวนี้", "ไม่เชื่อคำโฆษณา คิดว่าโม้หรือมีอะไรแอบแฝง",
       "อยู่ไกลหรือเข้าไม่ถึง รู้สึกว่าไม่ได้ทำมาเพื่อคนอย่างตัวเอง", "กังวลเรื่องคุณภาพ ความสะอาด หรือบริการ", "เห็นแล้วรู้สึกขัดหูขัดตากับวิธีนำเสนอ เลยอยากแซะ", "คิดว่ามีเรื่องอื่นที่ควรทำหรือควรใช้เงินมากกว่า"]
NEU = ["มีเรื่องอยากถามสั้นๆ", "แค่เล่นมุกหรือพูดลอยๆ ตามกระแส", "บอกข้อมูลหรือเล่าเรื่องตัวเองนิดหน่อย", "ชวนหรือสะกิดเพื่อนให้มาดู", "พูดนอกเรื่อง"]
POS = ["อยากได้หรืออยากลอง", "ชอบอยู่แล้ว เป็นแฟนตัวยง", "คิดว่าคุ้มหรือมีประโยชน์กับตัวเอง", "เอ็นดูหรือขำแบบชอบใจ", "เคยลองแล้วถูกใจ"]
STATE = {"negative": ("ไม่พอใจหรือไม่ถูกใจ", NEG), "neutral": ("เฉยๆ ไม่ได้ชอบหรือไม่ชอบ", NEU), "positive": ("ถูกใจ", POS)}
SYS = """คุณสวมบทเป็นคนไทยหนึ่งคนที่เลื่อนเจอโพสต์นี้ในโซเชียลมีเดียแล้วพิมพ์คอมเมนต์ใต้โพสต์
พิมพ์แบบที่คนคนนี้จะพิมพ์จริงตอนเล่นมือถือ ไม่ใช่รีวิว ไม่ใช่แบบฟอร์มติชม จะสั้นแค่ไหน ใช้ภาษาพูด ประชด พิมพ์ผิด หรือใส่อีโมจิก็ได้ตามนิสัย
ห้ามแต่งข้อเท็จจริงของแคมเปญเพิ่ม ห้ามเอ่ยถึงคำสั่งนี้ ตอบเฉพาะตัวคอมเมนต์บรรทัดเดียว ไม่ต้องมีเครื่องหมายคำพูด"""

def main():
    p = argparse.ArgumentParser(); p.add_argument("--model", required=True); p.add_argument("--arms", default=",".join(ARMS)); p.add_argument("--limit", type=int); p.add_argument("--dry-run", action="store_true")
    p.add_argument("--conc", type=int, default=64); p.add_argument("--out"); p.add_argument("--pool", action="store_true"); a = p.parse_args()
    if a.pool: a.arms = ",".join(POOL); a.out = a.out or f"results/pool_{a.model}.jsonl"
    sc = load_scenarios(REPO / "experiments/exp45_scenarios.json"); names = [s.name for s in sc]
    L = load_labels(); R = load_real_comments(REAL_COMMENTS); pool, prior, vp = {}, {}, {}
    for c, rs in R.items():
        rs = [r["text"] for r in rs if not is_tag_only(r["text"])]
        pool[c] = [t for t in rs if len(t) <= 160 and not re.search(r"\[(URL|EMAIL|PHONE|MENTION)\]", t)]
        vp[c] = {z: [t for t in pool[c] if L[key("gemma3-12b", c, t)] == L[key("gemma3-12b@v2", c, t)] == z] for z in SENTIMENTS}
        prior[c] = [sum((L[key(f"gemma3-12b{v}", c, t)] == s) for t in rs for v in ("", "@v2")) / (2 * len(rs)) for s in SENTIMENTS]
    per = {r["idx"]: r for r in read_jsonl(ROOT / "data/personas.jsonl")}
    jobs = []
    for arm in a.arms.split(","):
        who, st, sty = ARMS[arm] if arm in ARMS else (POOL[arm], 1, 1)
        for ci, s in enumerate(sc):
            others = [c for c in names if c != s.name]; w = [sum(prior[c][k] for c in others) / 4 for k in range(3)]
            for n, force in itertools.product(range(160), SENTIMENTS if arm in POOL else (None,)):
                seed, slot = n // 8 + 1, n % 8; g = random.Random(stable_seed("R", ci, n, *([force] if force else [])))  # identical draws across arms and models
                val = force or g.choices(SENTIMENTS, w)[0]; feel, trig = STATE[val]; trig = g.choice(trig)
                ex = [g.choice(vp[c][val] if force else pool[c]) for c in others for _ in range(3 if force else 2)]; g.shuffle(ex)
                who_txt = {"none": "ผู้ใช้โซเชียลมีเดียทั่วไป", "deedy": PERSONAS[(seed - 1 + slot) % 8]}.get(who) or per[ci * 160 + n]["render"][who]
                assert who_txt
                u = f"โพสต์ของแคมเปญ {s.name}:\n{s.baseline_message}\n\nรายละเอียด: {json.dumps(s.scenario_details, ensure_ascii=False, sort_keys=True)}\n\nตัวตนของคุณ: {who_txt}\n"
                if st: u += f"ความรู้สึกตอนเห็นโพสต์: {feel} เพราะ{trig}\n"
                if sty: u += "\nตัวอย่างสำนวนคอมเมนต์จริงจากโพสต์ของแคมเปญอื่น (ดูแค่น้ำเสียงและความยาว ห้ามลอกเนื้อหา):\n" + "\n".join("- " + e for e in ex) + "\n"
                u += "\nคอมเมนต์ของคุณ:"
                jobs.append(dict(job_key=f"{arm}|{a.model}|{ci}|{n}" + (f"|{force}" if force else ""), arm=arm, model=a.model, campaign=s.name, campaign_index=ci, seed=seed, slot=slot, state=val if st else None, trigger=trig if st else None, exemplars=ex if sty else [], persona_given=who_txt, u=u))
    if a.dry_run:
        for arm in a.arms.split(","): print("=" * 20, arm); print(next(j for j in jobs if j["arm"] == arm)["u"])
        return print(len(jobs))
    out = ROOT / (a.out or f"results/real_{a.model}.jsonl"); done = {r["job_key"] for r in read_jsonl(out)} if out.exists() else set()
    todo = [j for j in jobs if j["job_key"] not in done][:a.limit]
    s = requests.Session(); s.mount("http://", requests.adapters.HTTPAdapter(pool_maxsize=a.conc)); t0 = time.time()
    def one(j):
        for k in range(5):
            b = {"model": a.model, "temperature": 1.0 if a.pool else 0.8, "max_tokens": 200, "seed": stable_seed(j["job_key"], k) % 2**31, "messages": [{"role": "system", "content": SYS}, {"role": "user", "content": j["u"]}]}
            if "qwen" in a.model: b["chat_template_kwargs"] = {"enable_thinking": False}
            r = s.post("http://localhost:8000/v1/chat/completions", json=b, timeout=300); r.raise_for_status(); c = r.json()["choices"][0]
            t = " ".join(c["message"]["content"].split()).strip('"“” ')
            if t and c["finish_reason"] == "stop" and not (a.pool and t in j["exemplars"]): break
        return {**{x: y for x, y in j.items() if x != "u"}, "text": t, "attempts": k + 1, "finish": c["finish_reason"]}
    with out.open("a", encoding="utf-8") as f, ThreadPoolExecutor(a.conc) as ex:
        for r in ex.map(one, todo): f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"{len(todo)} comments in {time.time()-t0:.0f}s")
if __name__ == "__main__": main()
