"""CPU-only tests for scripts/run_poc.py against a fake OpenAI-compatible server.

Run: python -m pytest tests/test_run_poc.py -q
"""

import json
import subprocess
import sys
import threading
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import run_poc as poc  # noqa: E402

SCENARIOS = poc.load_scenarios(poc.SCENARIOS_PATH)


def persona_row(idx, th="ไทย"):
    campaign, rest = divmod(idx, 160)
    seed, slot = divmod(rest, 8)
    render = {"us": f"US person {idx}", "demo": f"demo {idx}", "th": f"{th} {idx}" if th else None}
    return {"idx": idx, "campaign_index": campaign, "seed": seed + 1, "slot": slot, "render": render}


PEOPLE = {idx: persona_row(idx) for idx in range(800)}


def write_personas(path, rows=None):
    rows = rows or PEOPLE.values()
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")


def tasks(arms=tuple(poc.ARMS), panel_size=8, model="qwen3-8b"):
    return poc.build_tasks(model, SCENARIOS, list(arms), list(range(1, 21)), list(range(5)), panel_size)


def prompt(task):
    return poc.build_task_prompt(task, poc.slot_personas(task, PEOPLE))


# ------------------------------------------------------------------ prompts


def test_design_size():
    planned = tasks()
    assert len(planned) == 1000 and len({t.key for t in planned}) == 1000
    assert set(Counter(t.arm for t in planned).values()) == {100}


def test_deedy8_prompt_is_byte_identical_to_repo():
    for task in tasks(["deedy8"]):
        ours, repo = prompt(task), poc.build_prompt(task.job, 8)
        assert [part.encode() for part in ours] == [part.encode() for part in repo]


@pytest.mark.parametrize("arm", [arm for arm in poc.ARMS if arm != "deedy8"])
def test_other_arms_change_only_persona_lines(arm):
    for task in tasks([arm]):
        (system, user), (repo_system, repo_user) = prompt(task), poc.build_prompt(task.job, 8)
        assert system == repo_system
        lines, repo_lines = user.split("\n"), repo_user.split("\n")
        assert len(lines) == len(repo_lines)
        changed = [i for i, (a, b) in enumerate(zip(lines, repo_lines)) if a != b]
        first = repo_lines.index("persona ตาม agent_id 1-8:") + 1
        assert changed == list(range(first, first + 8))
        given = poc.slot_personas(task, PEOPLE)
        assert lines[first : first + 8] == [
            f"{i + 1}. {g['persona_given']}" for i, g in enumerate(given)
        ]


def test_every_nemo_arm_uses_the_same_800_people():
    for arm in ("nemo_us", "nemo_demo", "nemo_th", "nemo_us_att", "nemo_th_att"):
        used = [g["persona_idx"] for t in tasks([arm]) for g in poc.slot_personas(t, PEOPLE)]
        assert used == list(range(800))


def test_nemo_us_8_rotates_eight_people_like_the_repo():
    for task in tasks(["nemo_us_8"]):
        used = [g["persona_idx"] for g in poc.slot_personas(task, PEOPLE)]
        assert used == [(task.seed - 1 + i) % 8 for i in range(8)]
        # same position as the repo gives to its own persona with that number
        repo_user = poc.build_prompt(task.job, 8)[1]
        assert all(f"\n{i + 1}. {poc.PERSONAS[p]}\n" in repo_user for i, p in enumerate(used))
        assert f"\n1. US person {used[0]}\n" in prompt(task)[1]


def test_panel_size_1_changes_only_the_persona_line_of_the_repo_prompt():
    for task in tasks(panel_size=1):
        (system, user), (repo_system, repo_user) = prompt(task), poc.build_prompt(task.job, 1)
        assert system == repo_system and "จำนวน 1 คน" in system
        lines, repo_lines = user.split("\n"), repo_user.split("\n")
        at = repo_lines.index("persona ตาม agent_id 1-1:") + 1
        given = poc.slot_personas(task, PEOPLE)[0]["persona_given"]
        assert lines == [*repo_lines[:at], f"1. {given}", *repo_lines[at + 1 :]]
        if task.arm == "deedy8" and task.first_slot == 0:
            assert user == repo_user


def test_panel_size_1_covers_the_same_people():
    planned = tasks(panel_size=1)
    assert len({t.key for t in planned}) == 8000
    assert all(f"|slot{t.first_slot}|" in t.key for t in planned)
    for arm in poc.ARMS:
        single = [g for t in tasks([arm], panel_size=1) for g in poc.slot_personas(t, PEOPLE)]
        panel = [g for t in tasks([arm]) for g in poc.slot_personas(t, PEOPLE)]
        assert single == panel
    assert len({t.request_seed for t in tasks(["none"], panel_size=1)}) == 800
    assert "\n1. US person 3\nรหัสสุ่ม" in prompt(tasks(["nemo_us"], panel_size=1)[3])[1]


# ---------------------------------------------------------------- attitudes


def test_attitudes_identical_across_arms_and_models_and_roughly_uniform():
    def drawn(arm, model):
        planned = tasks([arm], model=model)
        return [g["attitude"] for t in planned for g in poc.slot_personas(t, PEOPLE)]

    reference = drawn("deedy8_att", "qwen3-8b")
    for arm in ("nemo_us_att", "nemo_th_att", "none_att"):
        for model in ("qwen3-8b", "gemma3-12b"):
            assert drawn(arm, model) == reference
    assert all(220 < count < 314 for count in Counter(reference).values())  # 267 +/- 3.5 sd
    assert set(drawn("nemo_us", "qwen3-8b")) == {None}


def test_attitude_clauses_symmetric_and_name_no_output_value():
    words = {"skeptical": "ระแวง", "indifferent": "เฉยๆ ", "favourable": "เปิดรับ"}
    assert len({poc.ATTITUDE_CLAUSES[a].replace(w, "_") for a, w in words.items()}) == 1
    banned = [*poc.SENTIMENTS, *poc.ACTIONS, "บวก", "ลบ", "กลาง", "ไลก์", "ถูกใจ"]
    banned += ["แชร์", "เงียบ", "ตอบ", "คอมเมนต์", "ความคิดเห็น"]
    for clause in poc.ATTITUDE_CLAUSES.values():
        assert not [word for word in banned if word in clause.lower()]


# ------------------------------------------------- personas and slot mapping


def test_bad_render_fails_loudly():
    task = tasks(["nemo_th"])[0]
    with pytest.raises(ValueError, match="null or empty"):
        poc.slot_personas(task, {**PEOPLE, 5: persona_row(5, th=None)})
    with pytest.raises(ValueError, match="missing"):
        poc.slot_personas(task, {})
    with pytest.raises(ValueError, match="single-line"):
        poc.slot_personas(task, {**PEOPLE, 5: persona_row(5, th="a\nb")})


def test_slot_mapping():
    given = [
        {"slot": i, "persona_given": f"p{i}", "attitude": None, "persona_idx": i} for i in range(8)
    ]
    reverse = [{"agent_id": str(8 - i), "text": f"for {8 - i}"} for i in range(8)]
    joined, how = poc.attach_slots(reverse, given)
    assert how == "agent_id"
    assert [(a["slot"], a["text"], a["persona_given"]) for a in joined] == [
        (i, f"for {i + 1}", f"p{i}") for i in range(8)
    ]
    duplicate = [{"agent_id": "1", "text": str(i)} for i in range(8)]
    joined, how = poc.attach_slots(duplicate, given)
    assert how == "order" and [a["text"] for a in joined] == [str(i) for i in range(8)]


# ---------------------------------------------------------------- end to end


def answer(n=8, **override):
    agent = {"persona": "p", "action": "comment", "text": "ดี", "sentiment": "positive"}
    agent |= {"stance": "s", "narrative": "n", "rationale_summary": "r", "confidence": "high"}
    agents = [{"agent_id": str(i + 1), **agent} for i in range(n)]
    agents[0].update(override)
    return json.dumps({"agents": agents}, ensure_ascii=False)


class FakeServer:
    """reply(nth request for this prompt) -> (http status, content, finish_reason)"""

    def __init__(self, reply):
        self.requests, seen, lock = [], Counter(), threading.Lock()
        requests = self.requests

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def send(self, status, value):
                body = json.dumps(value).encode()
                self.send_response(status)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                self.send(200, {"data": [{"id": "qwen3-8b"}]})

            def do_POST(self):
                payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                user = payload["messages"][1]["content"]
                with lock:
                    requests.append(payload)
                    seen[user] += 1
                    nth = seen[user]
                status, content, finish = reply(nth)
                choice = {"message": {"content": content}, "finish_reason": finish}
                usage = {"prompt_tokens": 10, "completion_tokens": 20}
                self.send(status, {"choices": [choice], "usage": usage})

            def log_message(self, *_):
                pass

        self.http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.http.server_port}/v1"
        threading.Thread(target=self.http.serve_forever, daemon=True).start()


@pytest.fixture
def serve():
    servers = []

    def start(reply=lambda nth: (200, answer(), "stop")):
        servers.append(FakeServer(reply))
        return servers[-1]

    yield start
    for server in servers:
        server.http.shutdown()
        server.http.server_close()


def run(server, tmp_path, *extra, code=None):
    """Run the real CLI in a subprocess (the leak guard cannot be uninstalled)."""
    personas = tmp_path / "personas.jsonl"
    if not personas.exists():
        write_personas(personas)
    url = server.url if server else "http://127.0.0.1:9/v1"
    argv = ["--model", "qwen3-8b", "--base-url", url, "--personas", str(personas)]
    argv += ["--output", str(tmp_path / "out.jsonl"), "--backoff", "0", *extra]
    program = ["-c", code] if code else [str(ROOT / "scripts/run_poc.py")]
    return subprocess.run(
        [sys.executable, "-X", "utf8", *program, *argv],
        capture_output=True, text=True, encoding="utf-8", cwd=tmp_path, timeout=120,
    )  # fmt: skip


def rows(tmp_path):
    text = (tmp_path / "out.jsonl").read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines()]


def test_run_then_resume(serve, tmp_path):
    server = serve()
    first = run(server, tmp_path, "--seeds", "2", "--campaigns", "0,4")
    assert first.returncode == 0, first.stdout + first.stderr
    records = rows(tmp_path)
    assert len(records) == len(server.requests) == 2 * 2 * 10
    assert all(r["status"] == "ok" and r["attempts"] == 1 and not r["attempt_errors"] for r in records)
    assert all([a["slot"] for a in r["agents"]] == list(range(8)) for r in records)
    assert {r["campaign_index"] for r in records} == {0, 4}

    payload = server.requests[0]
    assert payload["temperature"] == 0.8 and payload["max_tokens"] == 4096
    assert payload["response_format"] == {"type": "json_object"}
    assert payload["chat_template_kwargs"] == {"enable_thinking": False}
    condition = ("interest", "post_affiliation_proxy", "baseline")
    job = poc.Job("exp5_application", "qwen3-8b", SCENARIOS[0], 1, *condition)
    repo_seed = poc.stable_seed(job.key, "openrouter") % 2_147_483_647
    seeds = {r["request_seed"] for r in records if (r["campaign_index"], r["seed"]) == (0, 1)}
    assert seeds == {repo_seed}

    # killed mid-write: the partial line goes, and only that call reruns
    path = tmp_path / "out.jsonl"
    path.write_bytes(path.read_bytes()[:-40])
    again = run(server, tmp_path, "--seeds", "2", "--campaigns", "0,4")
    assert again.returncode == 0 and "39 already done, 1 to run" in again.stdout
    assert len(server.requests) == 41 and len(rows(tmp_path)) == 40


def test_solo_run_keeps_slot_identity(serve, tmp_path):
    server = serve(lambda nth: (200, answer(1), "stop"))
    result = run(server, tmp_path, "--panel-size", "1", "--seeds", "3-3", "--campaigns", "1")
    assert result.returncode == 0, result.stdout + result.stderr
    records = rows(tmp_path)
    assert len(records) == 80
    for record in records:
        (agent,) = record["agents"]
        assert f"|slot{agent['slot']}|" in record["job_key"] and record["panel_size"] == 1
    solo = {a["slot"]: a["persona_idx"] for r in records if r["arm"] == "nemo_us" for a in r["agents"]}
    assert solo == {slot: 160 + 2 * 8 + slot for slot in range(8)}


def test_default_output_files():
    for extra, name in (([], "calls_m.jsonl"), (["--panel-size", "1"], "calls_m_solo.jsonl")):
        assert poc.parse_args(["--model", "m", *extra]).output == ROOT / "results" / name


def test_invalid_answers_are_retried_and_logged(serve, tmp_path):
    script = {
        1: (200, '{"agents": [', "length"),
        2: (200, "not json", "stop"),
        3: (200, answer(7), "stop"),
        4: (200, answer(sentiment="mixed", stance=""), "stop"),
        5: (503, "", None),
        6: (200, answer(), "stop"),
    }
    server = serve(script.get)
    result = run(server, tmp_path, "--limit", "1")
    assert result.returncode == 0, result.stdout + result.stderr
    (record,) = rows(tmp_path)
    errors = record["attempt_errors"]
    kinds = ["truncated", "invalid_json", "wrong_agent_count", "invalid_agent", "http_503"]
    assert [e["kind"] for e in errors] == kinds
    assert errors[3]["detail"] == "sentiment='mixed' x1, stance empty x1"
    assert errors[3]["valid_sentiments"] == {"positive": 7}
    assert record["attempts"] == 5  # the 503 is not a model answer
    base = server.requests[0]["seed"]
    assert [p["seed"] - base for p in server.requests] == [0, 1, 2, 3, 4, 4]
    assert record["request_seed"] == base + 4


def test_exhausted_call_is_recorded_not_dropped(serve, tmp_path):
    server = serve(lambda nth: (200, answer(action="dance") if nth <= 6 else answer(), "stop"))
    args = ("--limit", "1", "--arms", "nemo_us_att")
    result = run(server, tmp_path, *args)
    assert result.returncode == 1 and "FAILED nemo_us_att" in result.stdout
    (record,) = rows(tmp_path)
    assert record["status"] == "error" and record["attempts"] == 6 and len(server.requests) == 6
    assert record["slots_given"][0]["persona_given"].startswith("US person 0 (")
    # a plain rerun does not exceed the cap, so every arm gets the same number of tries
    assert run(server, tmp_path, *args).returncode == 1
    assert len(server.requests) == 6
    assert run(server, tmp_path, *args, "--max-attempts", "7").returncode == 0
    assert rows(tmp_path)[-1]["attempts"] == 7


def test_changed_personas_stop_a_resume(serve, tmp_path):
    server = serve()
    args = ("--limit", "1", "--arms", "nemo_th")
    assert run(server, tmp_path, *args).returncode == 0
    write_personas(tmp_path / "personas.jsonl", [persona_row(i, th="ใหม่") for i in range(800)])
    result = run(server, tmp_path, *args)
    assert result.returncode != 0 and "different prompt" in result.stderr


def test_null_render_stops_before_any_request(serve, tmp_path):
    server = serve()
    write_personas(tmp_path / "personas.jsonl", [persona_row(i, th=None) for i in range(800)])
    result = run(server, tmp_path, "--seeds", "1")
    assert result.returncode != 0 and "null or empty" in result.stderr and not server.requests


def test_dry_run_sends_nothing(tmp_path):
    result = run(None, tmp_path, "--dry-run")
    assert result.returncode == 0, result.stderr
    assert "1000 calls, 8000 agents" in result.stdout
    assert result.stdout.count("[system]") == 10 and not (tmp_path / "out.jsonl").exists()


# ------------------------------------------------------------------ leakage

GROUND_TRUTH = ROOT.parent / "1_data-prep/apify/data/campaign_sentiment_summary.csv"
IMPORT = f"import os, sys; sys.path.insert(0, {str(ROOT / 'scripts')!r}); import run_poc\n"


def test_full_run_opens_no_other_data_file(serve, tmp_path):
    code = (
        "import sys; opened = []\n"
        "sys.addaudithook(lambda e, a: opened.append(str(a[0])) if e == 'open' else None)\n"
        + IMPORT
        + "status = run_poc.main(sys.argv[1:])\n"
        "for path in sorted(set(opened)): print('OPENED', os.path.abspath(path))\n"
        "sys.exit(status)\n"
    )
    result = run(serve(), tmp_path, "--seeds", "1", code=code)
    assert result.returncode == 0, result.stdout + result.stderr
    lines = result.stdout.splitlines()
    opened = [Path(line.removeprefix("OPENED ")) for line in lines if line.startswith("OPENED ")]
    data = {
        path
        for path in opened
        if path.suffix.lower() in poc.DATA_SUFFIXES and not path.is_relative_to(sys.prefix)
    }
    assert data == {poc.SCENARIOS_PATH, tmp_path / "personas.jsonl", tmp_path / "out.jsonl"}
    assert not [path for path in opened if "data-prep" in str(path).lower()]


@pytest.mark.parametrize("target", [GROUND_TRUTH, ROOT / "results/labels.jsonl"])
def test_guard_blocks_ground_truth_and_labels(tmp_path, target):
    assert GROUND_TRUTH.exists()  # otherwise this would prove nothing
    code = IMPORT + f"run_poc.main(sys.argv[1:] + ['--dry-run', '--limit', '1'])\nopen({str(target)!r})\n"
    result = run(None, tmp_path, code=code)
    assert result.returncode != 0 and "Leakage guard: refusing" in result.stderr
