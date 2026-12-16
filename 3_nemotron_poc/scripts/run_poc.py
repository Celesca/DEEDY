#!/usr/bin/env python3
"""Generate the POC agent panels (see DESIGN.md and CONTRACT.md).

Prompts come from the repo's own build_prompt; only the persona lines in the
user message are swapped. This script never reads the ground-truth ratios or the
crawled comments: install_leak_guard() makes any such read raise.

Examples
  python scripts/run_poc.py --model qwen3-8b --dry-run
  python scripts/run_poc.py --model qwen3-8b --seeds 20
  python scripts/run_poc.py --model qwen3-8b --panel-size 1 --arms deedy8,nemo_us,nemo_th_att
  python scripts/run_poc.py --model qwen3-8b --limit 8 --output results/smoke/calls.jsonl
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import random
import re
import sys
import time
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path

sys.dont_write_bytecode = True  # importing the repo must not write __pycache__ there

ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parent / "MiroFish_App"
sys.path.insert(0, str(REPO))

import httpx  # noqa: E402

from experiments.run_llm_exp45 import (  # noqa: E402
    ACTIONS,
    PERSONAS,
    SENTIMENTS,
    Job,
    Scenario,
    build_prompt,
    load_scenarios,
    parse_agents,
    prompt_hash,
    record_is_complete,
    stable_seed,
)

SCENARIOS_PATH = REPO / "experiments" / "exp45_scenarios.json"
PERSONAS_PATH = ROOT / "data" / "personas.jsonl"
SLOTS = 8  # people per campaign x seed, whatever the panel size
GENERIC_PERSONA = "ผู้ใช้โซเชียลมีเดียทั่วไป"

# arm -> (persona source, attitude layer on?)
# us, demo, th: a different person per campaign x seed x slot. us_8: persona idx 0-7 everywhere.
ARMS: dict[str, tuple[str, bool]] = {
    "none": ("none", False),
    "deedy8": ("deedy8", False),
    "nemo_us": ("us", False),
    "nemo_demo": ("demo", False),
    "nemo_th": ("th", False),
    "deedy8_att": ("deedy8", True),
    "nemo_us_att": ("us", True),
    "nemo_th_att": ("th", True),
    "none_att": ("none", True),
    "nemo_us_8": ("us_8", False),
}

ATTITUDES = ("skeptical", "indifferent", "favourable")
ATTITUDE_CLAUSES = {
    "skeptical": " (โดยทั่วไปมีท่าทีระแวงต่อแคมเปญหรือโฆษณาลักษณะนี้)",
    "indifferent": " (โดยทั่วไปมีท่าทีเฉยๆ ต่อแคมเปญหรือโฆษณาลักษณะนี้)",
    "favourable": " (โดยทั่วไปมีท่าทีเปิดรับต่อแคมเปญหรือโฆษณาลักษณะนี้)",
}


# --------------------------------------------------------------- leak guard

DATA_SUFFIXES = (".csv", ".tsv", ".json", ".jsonl", ".parquet", ".xlsx", ".db", ".sqlite")


def install_leak_guard(allowed: list[Path]) -> None:
    """From now on, opening any data file that is not listed raises.

    Audit hooks cannot be removed, so only main() installs this."""

    def norm(path: object) -> str:
        return os.path.normcase(os.path.abspath(os.fsdecode(path)))

    permitted = {norm(path) for path in allowed}
    library = norm(sys.prefix) + os.sep

    def hook(event: str, args: tuple) -> None:
        if event != "open" or not isinstance(args[0], (str, bytes, os.PathLike)):
            return
        path = norm(args[0])
        if path.endswith(DATA_SUFFIXES) and path not in permitted and not path.startswith(library):
            raise RuntimeError(f"Leakage guard: refusing to open {path}")

    sys.addaudithook(hook)


# --------------------------------------------------------- personas, prompts


def load_personas(path: Path) -> dict[int, dict]:
    rows: dict[int, dict] = {}
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            row = json.loads(line)
            expected = row["campaign_index"] * 160 + (row["seed"] - 1) * 8 + row["slot"]
            if row["idx"] != expected:
                raise ValueError(f"{path}: idx {row['idx']} should be {expected}")
            if row["idx"] in rows:
                raise ValueError(f"{path}: duplicate idx {row['idx']}")
            rows[row["idx"]] = row
    return rows


def draw_attitude(campaign_index: int, seed: int, slot: int) -> str:
    """Uniform draw that depends on nothing but (campaign_index, seed, slot)."""
    key = stable_seed("poc-attitude-v1", campaign_index, seed, slot)
    return random.Random(key).choice(ATTITUDES)


@dataclass(frozen=True)
class Task:
    arm: str
    model: str
    campaign_index: int
    scenario: Scenario
    seed: int
    panel_size: int
    first_slot: int  # 0 for panels of 8; the single slot asked when panel_size is 1

    @property
    def job(self) -> Job:
        return Job(
            "exp5_application", self.model, self.scenario, self.seed,
            "interest", "post_affiliation_proxy", "baseline",
        )  # fmt: skip

    @property
    def key(self) -> str:
        slot = f"|slot{self.first_slot}" if self.panel_size == 1 else ""
        return f"{self.arm}|panel{self.panel_size}{slot}|{self.job.key}"

    @property
    def slots(self) -> range:
        return range(self.first_slot, self.first_slot + self.panel_size)

    @property
    def request_seed(self) -> int:
        """The repo's seed. It is the same in every arm, so arms are paired. Single-agent
        calls for slots 1-7 get their own, or arm `none` would repeat one request 8 times."""
        extra = (f"slot{self.first_slot}",) if self.first_slot else ()
        return stable_seed(self.job.key, "openrouter", *extra) % 2_147_483_647


def rotated(seed: int, slot: int) -> int:
    """Which of 8 fixed personas the repo's rotation puts in this slot."""
    return (seed - 1 + slot) % len(PERSONAS)


def slot_personas(task: Task, personas: dict[int, dict]) -> list[dict]:
    """What each slot of this call is given, in prompt order."""
    source, with_attitude = ARMS[task.arm]
    output = []
    for slot in task.slots:
        persona_idx = None
        if source == "none":
            text = GENERIC_PERSONA
        elif source == "deedy8":
            text = PERSONAS[rotated(task.seed, slot)]
        else:
            if source == "us_8":
                render, persona_idx = "us", rotated(task.seed, slot)
            else:
                render = source
                persona_idx = task.campaign_index * 160 + (task.seed - 1) * 8 + slot
            if persona_idx not in personas:
                raise ValueError(f"Arm {task.arm}: persona idx {persona_idx} is missing")
            text = personas[persona_idx]["render"].get(render)
            if not isinstance(text, str) or not text.strip():
                raise ValueError(
                    f"Arm {task.arm}: render '{render}' of persona idx {persona_idx} is null or empty"
                )
            if len(text.splitlines()) != 1:
                raise ValueError(f"Persona idx {persona_idx}: render '{render}' is not single-line")
        attitude = draw_attitude(task.campaign_index, task.seed, slot) if with_attitude else None
        if attitude:
            text += ATTITUDE_CLAUSES[attitude]
        output.append(
            {"slot": slot, "persona_given": text, "attitude": attitude, "persona_idx": persona_idx}
        )
    return output


def numbered(lines: list[str]) -> str:
    return "\n".join(f"{index}. {line}" for index, line in enumerate(lines, start=1))


def build_task_prompt(task: Task, given: list[dict]) -> tuple[str, str]:
    system, user = build_prompt(task.job, task.panel_size)
    # build_prompt always starts its persona rotation at slot 0
    repo_block = numbered([PERSONAS[rotated(task.seed, i)] for i in range(task.panel_size)])
    head, separator, tail = user.partition(repo_block)
    if not separator or repo_block in tail:
        raise RuntimeError("Persona block not found exactly once in the repo prompt")
    return system, head + numbered([item["persona_given"] for item in given]) + tail


def build_tasks(
    model: str,
    scenarios: list[Scenario],
    arms: list[str],
    seeds: list[int],
    campaigns: list[int],
    panel_size: int,
) -> list[Task]:
    """Campaign-major order: all arms share the prompt up to the persona lines, so calls of one
    campaign are neighbours and hit the server's prefix cache. Arms are interleaved."""
    return [
        Task(arm, model, campaign_index, scenarios[campaign_index], seed, panel_size, first_slot)
        for campaign_index in campaigns
        for seed in seeds
        for first_slot in range(0, SLOTS, panel_size)
        for arm in arms
    ]


# ------------------------------------------------------------------- client


class Rejected(Exception):
    """The model answered, but the answer breaks the validity rule."""

    def __init__(self, kind: str, detail: str, agents: list[dict] | None = None):
        super().__init__(detail)
        self.kind, self.detail, self.agents = kind, detail, agents or []


def check_content(content: str, finish_reason: str | None, panel_size: int) -> list[dict]:
    """The repo's rule: exactly panel_size agents and every one schema-valid."""
    try:
        agents = parse_agents(content, panel_size)
    except ValueError as error:  # includes JSONDecodeError
        if finish_reason == "length":
            kind = "truncated"
        elif isinstance(error, json.JSONDecodeError):
            kind = "invalid_json"
        else:
            kind = "no_agents"
        raise Rejected(kind, str(error)[:180]) from error
    if len(agents) != panel_size:
        raise Rejected("wrong_agent_count", f"{len(agents)}/{panel_size} agents", agents)
    if not all(agent["schema_valid"] for agent in agents):
        problems: Counter = Counter()
        for agent in agents:
            for field, allowed in (("action", ACTIONS), ("sentiment", SENTIMENTS)):
                if agent[field] not in allowed:
                    problems[f"{field}={agent[field][:40]!r}"] += 1
            for field in ("stance", "narrative", "rationale_summary"):
                if not agent[field]:
                    problems[f"{field} empty"] += 1
        detail = ", ".join(f"{name} x{count}" for name, count in sorted(problems.items()))
        raise Rejected("invalid_agent", detail, agents)
    return agents


def attach_slots(agents: list[dict], given: list[dict]) -> tuple[list[dict], str]:
    """Join each returned agent to what its slot was given."""
    ids = [agent["agent_id"].strip() for agent in agents]
    if sorted(ids) == sorted(str(index) for index in range(1, len(given) + 1)):
        mapped_by, order = "agent_id", [int(value) - 1 for value in ids]
    else:
        mapped_by, order = "order", list(range(len(agents)))
    joined = [{**agent, **given[position]} for agent, position in zip(agents, order)]
    return sorted(joined, key=lambda agent: agent["slot"]), mapped_by


async def run_task(
    client: httpx.AsyncClient,
    task: Task,
    given: list[dict],
    *,
    prior: dict,
    max_attempts: int,
    max_transport_errors: int = 6,
    backoff: float = 1.0,
    max_tokens: int = 4096,
    temperature: float = 0.8,
) -> dict:
    """Run one call until it is valid or max_attempts answers were rejected.

    Only model answers count as attempts and move the request seed. HTTP and network
    errors are logged with attempt=null and have their own limit. A call that ended in error
    in an earlier run continues from its logged attempts."""
    system, user = build_task_prompt(task, given)
    payload = {
        "model": task.model,
        "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}],
        "temperature": temperature,
        "max_tokens": max_tokens,
        "response_format": {"type": "json_object"},
    }
    if "qwen" in task.model.lower():
        payload["chat_template_kwargs"] = {"enable_thinking": False}

    errors: list[dict] = list(prior.get("attempt_errors") or [])
    attempts = sum(error["attempt"] is not None for error in errors)
    prompt_tokens = completion_tokens = wasted_tokens = transport_errors = 0
    agents: list[dict] = []
    status, mapped_by, finish_reason = "error", None, None
    started = time.monotonic()

    while attempts < max_attempts:
        payload["seed"] = task.request_seed + attempts
        try:
            response = await client.post("chat/completions", json=payload)
            response.raise_for_status()
            body = response.json()
            choice = body["choices"][0]
            content = choice["message"].get("content") or ""
        except (httpx.HTTPError, ValueError, KeyError, IndexError, TypeError) as error:
            if isinstance(error, httpx.HTTPStatusError):
                code = error.response.status_code
                kind, detail = f"http_{code}", error.response.text[:300]
                retryable = code in (408, 409, 429) or code >= 500
            else:
                kind, detail, retryable = "transport", f"{type(error).__name__}: {error}"[:300], True
            errors.append({"attempt": None, "kind": kind, "detail": detail})
            transport_errors += 1
            if not retryable or transport_errors >= max_transport_errors:
                break
            await asyncio.sleep(backoff * min(20.0, 2 ** (transport_errors - 1) + random.random()))
            continue

        attempts += 1
        usage = body.get("usage") or {}
        prompt_tokens = int(usage.get("prompt_tokens") or 0)
        completion_tokens = int(usage.get("completion_tokens") or 0)
        finish_reason = choice.get("finish_reason")
        try:
            agents, mapped_by = attach_slots(
                check_content(content, finish_reason, task.panel_size), given
            )
            status = "ok"
            break
        except Rejected as error:
            wasted_tokens += completion_tokens
            valid = [agent for agent in error.agents if agent["schema_valid"]]
            errors.append(
                {
                    "attempt": attempts,
                    "kind": error.kind,
                    "detail": error.detail,
                    "request_seed": payload["seed"],
                    "finish_reason": finish_reason,
                    "completion_tokens": completion_tokens,
                    # lets the eval ask whether rejection selects on sentiment
                    "valid_agents": len(valid),
                    "valid_sentiments": dict(Counter(agent["sentiment"] for agent in valid)),
                    "valid_actions": dict(Counter(agent["action"] for agent in valid)),
                }
            )

    record = {
        "job_key": task.key,
        "status": status,
        "arm": task.arm,
        "model": task.model,
        "campaign": task.scenario.name,
        "campaign_index": task.campaign_index,
        "seed": task.seed,
        "panel_size": task.panel_size,
        "first_slot": task.first_slot,
        "attempts": attempts,
        "attempt_errors": errors,
        "request_seed": task.request_seed + max(0, attempts - 1),
        "prompt_sha256": prompt_hash(system, user),
        "latency_seconds": time.monotonic() - started,
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "wasted_completion_tokens": wasted_tokens,
        "finish_reason": finish_reason,
        "temperature": temperature,
        "max_tokens": max_tokens,
        "mapped_by": mapped_by,
        "agents": agents,
    }
    if status != "ok":
        record["slots_given"] = given
    return record


# ------------------------------------------------------- resume, orchestrate


def load_records(path: Path) -> dict[str, dict]:
    """Last line per job_key wins. A half-written last line (killed run) is cut off."""
    if not path.exists():
        return {}
    data = path.read_bytes()
    if data and not data.endswith(b"\n"):
        keep = data.rfind(b"\n") + 1
        print(f"WARNING: cutting a half-written last line from {path}")
        with path.open("r+b") as handle:
            handle.truncate(keep)
        data = data[:keep]
    records = {}
    for line in data.decode("utf-8").split("\n"):
        if line.strip():
            record = json.loads(line)
            records[record["job_key"]] = record
    return records


async def check_server(client: httpx.AsyncClient, model: str) -> None:
    response = await client.get("models", timeout=10)
    response.raise_for_status()
    served = [item["id"] for item in response.json()["data"]]
    if model not in served:
        raise SystemExit(f"Server at {client.base_url} serves {served}, not {model!r}")


async def run_all(
    tasks: list[Task],
    given: dict[str, list[dict]],
    records: dict[str, dict],
    args: argparse.Namespace,
) -> float:
    """Run tasks, appending each record as it finishes. Returns the wall time."""
    queue = iter(tasks)
    done = 0
    async with httpx.AsyncClient(
        base_url=args.base_url.rstrip("/") + "/",
        timeout=httpx.Timeout(args.timeout, connect=10),
        limits=httpx.Limits(
            max_connections=args.concurrency, max_keepalive_connections=args.concurrency
        ),
        trust_env=False,
    ) as client:
        await check_server(client, args.model)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        started = time.monotonic()
        with args.output.open("a", encoding="utf-8", newline="\n") as handle:

            async def worker() -> None:
                nonlocal done
                for task in queue:
                    record = await run_task(
                        client,
                        task,
                        given[task.key],
                        prior=records.get(task.key, {}),
                        max_attempts=args.max_attempts,
                        backoff=args.backoff,
                    )
                    records[task.key] = record
                    handle.write(json.dumps(record, ensure_ascii=False, sort_keys=True) + "\n")
                    handle.flush()
                    done += 1
                    if done % 25 == 0 or done == len(tasks):
                        elapsed = time.monotonic() - started
                        print(f"progress={done}/{len(tasks)} {elapsed:.0f}s", flush=True)

            await asyncio.gather(*(worker() for _ in range(args.concurrency)))
        return time.monotonic() - started


def print_summary(tasks: list[Task], records: dict[str, dict]) -> int:
    """Per-arm audit of retries and failures over all selected calls. Returns failed calls."""
    by_arm: dict[str, list[dict]] = defaultdict(list)
    for task in tasks:
        by_arm[task.arm].append(records[task.key])
    failed_total = 0
    print(f"\n{'arm':<13}{'calls':>6}{'ok':>6}{'failed':>8}{'retried':>9}{'by_order':>10}  errors by kind")
    for arm, rows in by_arm.items():
        failed = sum(row["status"] != "ok" for row in rows)
        retried = sum(row["attempts"] > 1 for row in rows)
        by_order = sum(row["mapped_by"] == "order" for row in rows)
        kinds = Counter(error["kind"] for row in rows for error in row["attempt_errors"])
        failed_total += failed
        print(
            f"{arm:<13}{len(rows):>6}{len(rows) - failed:>6}{failed:>8}{retried:>9}{by_order:>10}"
            f"  {dict(kinds) or '-'}"
        )
    for task in tasks:
        record = records[task.key]
        if record["status"] != "ok":
            last = record["attempt_errors"][-1]
            print(f"FAILED {task.key}: {last['kind']} {last['detail']}")
    return failed_total


# ---------------------------------------------------------------------- CLI


def parse_seeds(text: str) -> list[int]:
    if re.fullmatch(r"\d+", text):
        seeds = list(range(1, int(text) + 1))
    else:
        seeds = []
        for part in filter(None, text.split(",")):
            low, _, high = part.partition("-")
            seeds.extend(range(int(low), int(high or low) + 1))
    if not seeds or min(seeds) < 1 or max(seeds) > 20:
        raise argparse.ArgumentTypeError("seeds must be within 1-20")
    return sorted(set(seeds))


def parse_arms(text: str) -> list[str]:
    arms = [arm.strip() for arm in text.split(",") if arm.strip()]
    unknown = set(arms) - set(ARMS)
    if unknown or not arms:
        raise argparse.ArgumentTypeError(f"unknown arms {sorted(unknown)}; choose from {list(ARMS)}")
    return list(dict.fromkeys(arms))


def parse_campaigns(text: str) -> list[int]:
    campaigns = sorted({int(part) for part in text.split(",")})
    if campaigns[0] < 0 or campaigns[-1] > 4:
        raise argparse.ArgumentTypeError("campaigns are indices 0-4 in exp45_scenarios.json order")
    return campaigns


def parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--model", required=True, help="served model name, e.g. qwen3-8b")
    parser.add_argument("--base-url", default="http://localhost:8000/v1")
    parser.add_argument("--arms", type=parse_arms, default=list(ARMS), help="comma separated")
    parser.add_argument(
        "--seeds",
        type=parse_seeds,
        default=list(range(1, 21)),
        help="N = seeds 1..N; or a list/range such as 5-10 or 3,7 or 3-3",
    )
    parser.add_argument("--campaigns", type=parse_campaigns, default=list(range(5)), help="e.g. 0,3")
    parser.add_argument(
        "--panel-size", type=int, choices=(1, 8), default=8, help="1 = same people, one call per slot"
    )
    parser.add_argument("--limit", type=int, help="only the first N planned calls")
    parser.add_argument("--concurrency", type=int, default=48)
    parser.add_argument("--max-attempts", type=int, default=6, help="model answers tried per call")
    parser.add_argument("--timeout", type=float, default=600)
    parser.add_argument("--backoff", type=float, default=1.0, help="scale of HTTP retry waits")
    parser.add_argument("--personas", type=Path, default=PERSONAS_PATH)
    parser.add_argument("--output", type=Path, help="default results/calls_<model>[_solo].jsonl")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    if args.concurrency < 1 or args.max_attempts < 1 or (args.limit is not None and args.limit < 1):
        parser.error("--concurrency, --max-attempts and --limit must be at least 1")
    if args.output is None:
        safe_model = re.sub(r"[^A-Za-z0-9._-]", "_", args.model)
        solo = "_solo" if args.panel_size == 1 else ""
        args.output = ROOT / "results" / f"calls_{safe_model}{solo}.jsonl"
    return args


def dry_run(tasks: list[Task], given: dict[str, list[dict]], args: argparse.Namespace) -> None:
    for arm in dict.fromkeys(task.arm for task in tasks):
        selected = [task for task in tasks if task.arm == arm]
        system, user = build_task_prompt(selected[0], given[selected[0].key])
        longest = max(len("".join(build_task_prompt(t, given[t.key]))) for t in selected)
        print(f"\n{'=' * 20} {arm}: {len(selected)} calls, longest prompt {longest} chars")
        print(f"[system]\n{system}\n[user]\n{user}")
        drawn = Counter(item["attitude"] for task in selected for item in given[task.key])
        if None not in drawn:
            print(f"[attitudes drawn] {dict(drawn)}")
    print(f"\n{len(tasks)} calls, {len(tasks) * args.panel_size} agents -> {args.output}")


def main(argv: list[str] | None = None) -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    args = parse_args(argv)
    install_leak_guard([SCENARIOS_PATH, args.personas, args.output])

    scenarios = load_scenarios(SCENARIOS_PATH)
    tasks = build_tasks(
        args.model, scenarios, args.arms, args.seeds, args.campaigns, args.panel_size
    )[: args.limit]
    needs_nemotron = any(ARMS[task.arm][0] not in ("none", "deedy8") for task in tasks)
    personas = load_personas(args.personas) if needs_nemotron else {}
    # All persona text is resolved here, so a missing render stops the run before any request.
    given = {task.key: slot_personas(task, personas) for task in tasks}

    if args.dry_run:
        dry_run(tasks, given, args)
        return 0

    records = load_records(args.output)
    pending = []
    for task in tasks:
        record = records.get(task.key, {})
        current_hash = prompt_hash(*build_task_prompt(task, given[task.key]))
        if record and record["prompt_sha256"] != current_hash:
            raise SystemExit(
                f"{args.output}: {task.key} was generated from a different prompt "
                "(personas changed?). Move the old file away, then rerun."
            )
        if not record_is_complete(record, args.panel_size):
            pending.append(task)
    print(f"{len(tasks)} calls planned, {len(tasks) - len(pending)} already done, {len(pending)} to run")

    if pending:
        wall = asyncio.run(run_all(pending, given, records, args))
        ran = [records[task.key] for task in pending]
        kept = sum(row["completion_tokens"] for row in ran if row["status"] == "ok")
        wasted = sum(row["wasted_completion_tokens"] for row in ran)
        print(
            f"\n{wall:.1f}s wall, {(kept + wasted) / max(wall, 1e-9):.0f} completion tok/s overall "
            f"({kept} tokens kept, {wasted} in rejected answers)"
        )
    failed = print_summary(tasks, records)
    if failed:
        print(f"{failed} calls not ok. Rerun to resume; raise --max-attempts for exhausted ones.")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
