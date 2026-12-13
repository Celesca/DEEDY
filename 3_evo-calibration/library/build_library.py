#!/usr/bin/env python3
"""Pre-generate the KOL reaction library for evolutionary calibration.

Each library cell is one combination of discrete KOL genes for one campaign:

  grounding   grounded (campaign message + scenario facts) | name_only
  language    thai_context (Thai pragmatic guidance) | generic_translated
  frame       baseline | clarity (grounded cells only)
  stance      0-3: number of critical-disposition personas in the 8-person
              panel is 0, 2, 4 or 6
  model       a locally hosted open model

Prompts are built only from exp45_scenarios.json (scenario facts S) and the
persona lists below. No authentic comment, label, proportion or summary (G) is
read by this script, so nothing from G can reach a prompt.

Run against any OpenAI-compatible endpoint, e.g. a local vLLM server:
  python build_library.py --base-url http://localhost:8000/v1 --model qwen3.5-9b
  python build_library.py --dry-run          # plan + sample prompts, no calls
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "MiroFish_App"))
from experiments.run_llm_exp45 import (  # noqa: E402
    PERSONAS as BASE_PERSONAS,
    Scenario,
    load_scenarios,
    mechanism_description,
    parse_agents,
)

SCENARIOS = ROOT / "MiroFish_App" / "experiments" / "exp45_scenarios.json"
POSTS = json.loads((Path(__file__).parent / "posts.json").read_text(encoding="utf-8"))
GROUNDINGS = ("grounded", "name_only", "post")
PANEL = 8
SEEDS = (1, 2, 3, 4, 5)
FEED, NETWORK = "interest", "post_affiliation_proxy"

# Critical dispositions, written to be campaign-agnostic: each describes how a
# person tends to read any campaign, never what they think of a specific one.
CRITICAL_PERSONAS = (
    "ผู้บริโภคที่เคยเจอโปรโมชันเงื่อนไขซับซ้อนมาก่อน จึงไม่ค่อยเชื่อโฆษณาและมักถามหาข้อจำกัด",
    "คนที่วิจารณ์ตรงไปตรงมาในคอมเมนต์ ไม่เกรงใจแบรนด์หรือองค์กรใหญ่",
    "ผู้ใช้ที่ใส่ใจความโปร่งใส มักตั้งคำถามเมื่อข้อมูลไม่ครบหรือคลุมเครือ",
    "คนที่ค่าใช้จ่ายรายเดือนตึงมือ ประเมินทุกข้อเสนอจากภาระที่ต้องจ่ายจริง",
    "ผู้ใช้ที่ชอบแซวหรือประชดในโซเชียล ใช้มุกตลกเป็นวิธีวิจารณ์",
    "คนที่ไม่ค่อยไว้ใจการสื่อสารเชิงประชาสัมพันธ์โดยทั่วไป ไม่ว่าจะมาจากใคร",
)
STANCE_CRITICAL_COUNT = {0: 0, 1: 2, 2: 4, 3: 6}

THAI_PRAGMATICS = (
    "อนุญาตภาษาพูด อีโมจิ การสะกดไม่เป็นทางการ และไทยปนอังกฤษเล็กน้อยตามบริบท "
    "แต่ละคนต้องเป็นธรรมชาติ แตกต่างกัน และไม่เหมารวมภูมิภาคหรือวัย"
)

OUTPUT_SPEC = """คืน JSON object เดียวที่มี `agents` array จำนวน {n} รายการ แต่ละรายการมี keys: agent_id, persona, action, text, sentiment, stance, narrative, rationale_summary, confidence
ให้แต่ละคนเลือก action หนึ่งค่า: silence, like, share, comment, reply และระบุ sentiment เป็น positive, neutral หรือ negative
ถ้า action เป็น silence ให้ text เป็นสตริงว่าง ห้ามใช้ markdown หรือเพิ่ม key อื่นนอก JSON object
IMPORTANT: property names and enum values must remain exactly in English."""

OUTPUT_SPEC_EN = """Return one JSON object with an `agents` array of {n} items. Each item has keys: agent_id, persona, action, text, sentiment, stance, narrative, rationale_summary, confidence.
Each agent picks one action: silence, like, share, comment, reply, and a sentiment: positive, neutral or negative.
If action is silence, text is an empty string. No markdown and no extra keys."""


@dataclass(frozen=True)
class Cell:
    campaign: str
    grounding: str
    language: str
    frame: str
    stance: int
    seed: int

    @property
    def key(self) -> str:
        return f"{self.campaign}|{self.grounding}|{self.language}|{self.frame}|s{self.stance}|{self.seed}"


def cells(scenarios: list[Scenario]) -> list[Cell]:
    out = []
    for s, grounding, language, stance, seed in itertools.product(
        scenarios, GROUNDINGS, ("thai_context", "generic_translated"),
        STANCE_CRITICAL_COUNT, SEEDS,
    ):
        frames = ("baseline", "clarity") if grounding == "grounded" else ("none",)
        out.extend(Cell(s.name, grounding, language, f, stance, seed) for f in frames)
    return out


def panel(stance: int, seed: int) -> list[str]:
    """The base panel rotated by seed, with its last slots swapped for critical personas."""
    start = (seed - 1) % len(BASE_PERSONAS)
    base = [BASE_PERSONAS[(start + i) % len(BASE_PERSONAS)] for i in range(PANEL)]
    k = STANCE_CRITICAL_COUNT[stance]
    critical = [CRITICAL_PERSONAS[(seed - 1 + i) % len(CRITICAL_PERSONAS)] for i in range(k)]
    return base[: PANEL - k] + critical


def build_prompt(cell: Cell, scenario: Scenario) -> tuple[str, str]:
    personas = panel(cell.stance, cell.seed)
    roster = "\n".join(f"{i + 1}. {p}" for i, p in enumerate(personas))
    if cell.language == "thai_context":
        system = (
            f"คุณจำลองแผงผู้ใช้โซเชียลมีเดียชาวไทยจำนวน {PANEL} คนหลังได้รับ exposure ต่อแคมเปญ\n"
            "ใช้เฉพาะข้อมูลและ persona ที่ให้ ห้ามอ้างว่าเห็นความคิดเห็นจริง ห้ามเดาสัดส่วนผลลัพธ์จริง "
            "และห้ามสร้างเงื่อนไขแคมเปญเพิ่มเติม\n"
            f"{THAI_PRAGMATICS}\n" + OUTPUT_SPEC.format(n=PANEL)
        )
    else:
        system = (
            f"You simulate a panel of {PANEL} social-media users reacting to a campaign. "
            "Write each reaction text in Thai, without Thai-specific pragmatic, regional or "
            "code-mixing guidance. Use only the information and personas given; do not invent "
            "campaign facts or claim to have seen real comments.\n" + OUTPUT_SPEC_EN.format(n=PANEL)
        )
    if cell.grounding == "post":
        # One real campaign post per cell, rotated by seed: the stimulus the
        # commenters saw (make_posts.py), never their comments.
        posts = POSTS[cell.campaign]
        post = posts[(cell.seed - 1) % len(posts)]
        source = f"{post['platform']} {post['author']}".strip()
        context = f"แคมเปญ: {scenario.name}\nโพสต์ที่ผู้ใช้เห็นในฟีด ({source}):\n{post['text']}"
    elif cell.grounding == "grounded":
        message = scenario.clarity_message if cell.frame == "clarity" else scenario.baseline_message
        context = (
            f"แคมเปญ: {scenario.name}\nข้อความที่ได้รับ:\n{message}\n\n"
            f"รายละเอียดสถานการณ์ที่อนุญาต:\n"
            f"{json.dumps(scenario.scenario_details, ensure_ascii=False, sort_keys=True)}\n\n"
            f"{mechanism_description(FEED, NETWORK)}"
        )
    else:
        context = f"ชื่อหัวข้อเท่านั้น: {scenario.name}\nไม่มีรายละเอียดแคมเปญเพิ่มเติม"
    user = f"{context}\n\npersona ตาม agent_id 1-{PANEL}:\n{roster}\nรหัสสุ่มการทดลอง: {cell.seed}"
    return system, user


def call(base_url: str, model: str, system: str, user: str, temperature: float, timeout: int) -> str:
    body = json.dumps({
        "model": model,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "temperature": temperature,
        "max_tokens": 3000,
        "response_format": {"type": "json_object"},
        # vLLM extension: Qwen3-family templates otherwise emit a thinking block.
        "chat_template_kwargs": {"enable_thinking": False},
    }).encode()
    request = urllib.request.Request(
        f"{base_url.rstrip('/')}/chat/completions", data=body,
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read())["choices"][0]["message"]["content"]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base-url", default="http://localhost:8000/v1")
    parser.add_argument("--model", help="served model name; also the library's model gene value")
    parser.add_argument("--temperature", type=float, default=0.8)
    parser.add_argument("--retries", type=int, default=3)
    parser.add_argument("--timeout", type=int, default=300)
    parser.add_argument("--workers", type=int, default=16, help="concurrent requests to the server")
    parser.add_argument("--groundings", nargs="+", choices=GROUNDINGS, default=list(GROUNDINGS))
    parser.add_argument("--limit", type=int, help="only the first N cells (smoke test)")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--output", type=Path, default=Path(__file__).parent / "output")
    args = parser.parse_args()

    scenarios = {s.name: s for s in load_scenarios(SCENARIOS)}
    plan = [c for c in cells(list(scenarios.values())) if c.grounding in args.groundings][: args.limit]
    args.output.mkdir(parents=True, exist_ok=True)

    if args.dry_run:
        per_campaign = len(plan) // len(scenarios)
        print(f"{len(plan)} calls per model ({per_campaign} per campaign), {len(plan) * PANEL} reactions")
        samples = [c for c in plan if c.seed == 1 and c.campaign == "Parameter Gelato"
                   and c.stance in (0, 3) and c.frame in ("baseline", "none")
                   and c.language == "thai_context"]
        with (args.output / "sample_prompts.md").open("w", encoding="utf-8") as handle:
            for c in samples:
                system, user = build_prompt(c, scenarios[c.campaign])
                handle.write(f"## {c.key}\n\n**System**\n\n```text\n{system}\n```\n\n"
                             f"**User**\n\n```text\n{user}\n```\n\n")
        print(f"wrote {args.output / 'sample_prompts.md'}")
        return 0

    if not args.model:
        parser.error("--model is required unless --dry-run")
    out_path = args.output / f"library_{args.model.replace('/', '_')}.jsonl"
    done = set()
    if out_path.exists():
        records = (json.loads(line) for line in out_path.open(encoding="utf-8"))
        done = {record["cell"] for record in records if record["agents"]}
    def run_cell(cell: Cell) -> dict:
        system, user = build_prompt(cell, scenarios[cell.campaign])
        agents, error, started = None, None, time.time()
        for _ in range(args.retries):
            try:
                agents = parse_agents(
                    call(args.base_url, args.model, system, user, args.temperature, args.timeout), PANEL
                )
                break
            except (ValueError, KeyError, urllib.error.URLError, TimeoutError) as exc:
                error = f"{type(exc).__name__}: {exc}"
        return {
            "cell": cell.key, "model": args.model, **cell.__dict__,
            "prompt_sha256": hashlib.sha256((system + "\x1f" + user).encode()).hexdigest(),
            "agents": agents, "error": None if agents else error,
            "seconds": round(time.time() - started, 2),
        }

    todo = [cell for cell in plan if cell.key not in done]
    with out_path.open("a", encoding="utf-8") as handle, ThreadPoolExecutor(args.workers) as pool:
        for index, future in enumerate(as_completed(pool.submit(run_cell, c) for c in todo), 1):
            handle.write(json.dumps(future.result(), ensure_ascii=False) + "\n")
            handle.flush()
            if index % 20 == 0:
                print(f"{index}/{len(todo)}", flush=True)
    print(f"wrote {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
