"""English test, stages that need no real comments: run_en.py <served model>. A/B panels, then 5 appraisals per person."""
import json, sys, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import requests
sys.path.insert(0, 'scripts')
from eval_common import read_jsonl, stable_seed
from experiments.run_llm_exp45 import parse_agents
EN = Path(__file__).parent; m = sys.argv[1]; S = json.loads((EN / "scenarios.json").read_text(encoding="utf-8")); P = list(read_jsonl(EN / "data/personas.jsonl"))
D8 = ["Working adult in a big city, cares about value and reads the terms before buying", "College student in a smaller town, mostly uses TikTok, likes casual language",
      "Middle-aged parent, uses Facebook, cares about safety and real costs", "Office worker who likes trying new products but watches prices",
      "Small business owner, cares about credibility and economic impact", "Retired consumer who reads the details and asks staff before deciding",
      "Food and lifestyle creator, cares about image and viral topics", "Ordinary user who does not follow brands and usually reads without commenting"]
SYS = """You simulate a panel of 8 American social media users after exposure to a campaign message.
Use only the facts, situation, feed mechanism and personas given. Do not claim to have seen real comments, do not guess the real share of outcomes, and do not invent extra campaign conditions.
Each person chooses one action: silence, like, share, comment, reply, and a sentiment: positive, neutral or negative.
`rationale_summary` must be one short sentence the simulated user is willing to disclose, not chain-of-thought or step-by-step analysis.
Return a single JSON object with an `agents` array of 8 items. Each item has the keys: agent_id, persona, action, text, sentiment, stance, narrative, rationale_summary, confidence
If action is silence, text is an empty string, but sentiment, stance, narrative and rationale_summary are still required. No markdown and no other keys outside the JSON object.
IMPORTANT: property names and enum values must remain exactly in English. Do not translate, rename, omit, or add properties.
Example of one item: {"agent_id":"1","persona":"...","action":"comment","text":"...","sentiment":"neutral","stance":"question","narrative":"conditions","rationale_summary":"Wants to know the terms before deciding","confidence":"medium"}"""
K = ["relevance", "value", "trust", "hassle", "access_difficulty"]
ASYS = """You are a consumer researcher. Judge how ONE specific person would realistically see a campaign, given their age, income implied by occupation and education, habits, location and temperament. Be discriminating: use the whole 1-5 scale, most campaigns do not suit most people, and different people must get different scores.
relevance: how much this matters to this person. value: how worth the money/effort it is for them. trust: how far they would believe the offer. hassle: how burdensome the conditions are for them. access_difficulty: how hard it is for them to actually get or use it.
"""
TXT = "dislike: the most likely specific thing that would annoy THIS person (short phrase). like: the most likely specific thing that would appeal to THIS person (short phrase). Do not invent facts about the campaign."
I5 = {k: {"type": "integer", "minimum": 1, "maximum": 5} for k in K}; ST = {k: {"type": "string", "maxLength": 160} for k in ("dislike", "like")}
sch = lambda p: {"type": "object", "properties": p, "required": list(p), "additionalProperties": False}
http = requests.Session(); http.mount("http://", requests.adapters.HTTPAdapter(pool_maxsize=64))
def chat(sys_, u, seed, **kw):
    b = {"model": m, "seed": seed % 2**31, "messages": [{"role": "system", "content": sys_}, {"role": "user", "content": u}], **kw}
    if "qwen" in m: b["chat_template_kwargs"] = {"enable_thinking": False}
    r = http.post("http://localhost:8000/v1/chat/completions", json=b, timeout=300); r.raise_for_status(); return r.json()["choices"][0]["message"]["content"]
det = lambda s: json.dumps(s["scenario_details"], ensure_ascii=False, sort_keys=True)
def panel(j):
    arm, c, seed = j; s = S[c]; who = [D8[(seed - 1 + k) % 8] for k in range(8)] if arm == "A" else [P[c * 160 + (seed - 1) * 8 + k]["us"] for k in range(8)]
    u = (f"Experiment: exp5_application\nCampaign: {s['name']}\nMessage condition: baseline\nMessage received:\n{s['baseline_message']}\n\nAllowed situation details:\n{det(s)}\n\n"
         "Feed policy: posts are ranked by interest and similarity to the user's profile\nNetwork assumption: users are grouped by shared source post; this is a proxy, not a real reply network\n\n"
         "persona by agent_id 1-8:\n" + "\n".join(f"{i}. {w}" for i, w in enumerate(who, 1)) + f"\nExperiment random code: {seed}")
    for t in range(3):
        try:
            a = parse_agents(chat(SYS, u, stable_seed("en", c, seed) + t, temperature=0.8, max_tokens=4096, response_format={"type": "json_object"}), 8)
            if len(a) == 8 and all(x["schema_valid"] for x in a): return dict(arm=arm, model=m, ad=c, seed=seed, attempts=t + 1, agents=a)
        except (ValueError, KeyError): pass
    return dict(arm=arm, model=m, ad=c, seed=seed, attempts=3, agents=[])
def appraise(j):
    i, k = j; s = S[i // 160]; u = f"Person: {P[i]['us']}\n\nCampaign: {s['name']}\n{s['baseline_message']}\nDetails: {det(s)}"; full = k == 0
    for t in range(4):
        try: return {"idx": i, "rep": k, **json.loads(chat(ASYS + (TXT if full else "Return only the five scores."), u, stable_seed("en-app", i, k, t), temperature=0.3 if full else 0.7, max_tokens=400, structured_outputs={"json": sch({**I5, **ST} if full else I5)}))}
        except json.JSONDecodeError: pass
    raise RuntimeError(j)
def stage(name, fn, jobs):
    f = EN / f"results/{name}_{m}.jsonl"
    if f.exists(): return print(name, "exists")
    t0 = time.time()
    with ThreadPoolExecutor(64) as ex: rs = list(ex.map(fn, jobs))
    f.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rs), encoding="utf-8"); print(name, len(rs), round(time.time() - t0), "s", flush=True)
stage("panels", panel, [(a, c, s) for a in "AB" for c in range(10) for s in range(1, 21)])
stage("appraisal", appraise, [(i, k) for k in range(5) for i in range(1600)])
