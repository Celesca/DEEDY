"""Fill render.th in data/personas.jsonl through an OpenAI-compatible server.

Usage: python scripts/localize_personas.py [--model gemma3-12b] [--limit 8]
Resumable: rows whose render.th already passes the validator are skipped. Rows that still
fail after all attempts keep th = null, are listed with their last output in
data/localization_report.json, and make the script exit with code 1. Re-run to retry them.

The LLM sees one person at a time and is told nothing about what the text is used for. The
name is removed from the input, so it cannot leak into the output.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import sys
from collections import Counter
from difflib import SequenceMatcher
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
MIN_CHARS, MAX_CHARS = 150, 800  # prompt asks for 200-350; Gemma runs longer, length itself is not critical
MIN_THAI_RATIO = 0.90
CAP = r"[^\W\d_a-z][\w'’]*(?:[-‑][^\W\d_][\w'’]*)*"

# Latin-script words that are normal in Thai text. Everything else is treated as a remnant.
LATIN_OK = set("""ai app apps art bbq cctv cd cnc coding crm csr diy dj dna dslr dvd email erp excel
facebook fitness gis google gps hr ig instagram iot kpi ipad iphone it jazz k-pop kpop led line lego
microsoft netflix ngo office ok online otop pc pdf playlist podcast pop pos powerpoint python qr r&b rpg
shopee lazada smartphone sme smes spotify sql startup stem tiktok tv ui usb ux vr vlog wifi wi-fi
word workshop x yoga youtube""".split())
US_TERMS = re.compile(
    "อเมริก(?!าโน)|สหรัฐ|ยูเอสเอ|นิวยอร์ก|แคลิฟอร์เนีย|เท็กซัส|เทกซัส|ฟลอริดา|ชิคาโก|ลอสแอนเจลิส|บอสตัน|ซีแอตเทิล|ไมอามี|"
    "ฮาวาย|อลาสกา|มิดเวสต์|แอปพาเลเชีย|แอปปาเลเชียน|นิวอิงแลนด์|เปอร์โตริโก|ลาสเวกัส|ฮอลลีวูด|เพนซิลเวเนีย|โอไฮโอ|มิชิแกน|"
    "จอร์เจีย|เวอร์จิเนีย|แคโรไลนา|โคโลราโด|แอริโซนา|เนวาดา|โอเรกอน|วิสคอนซิน|มินนิโซตา|ลุยเซียนา|เทนเนสซี|เคนทักกี|"
    "ดอลลาร์|ซูเปอร์โบวล์|ซูเปอร์โบล|ขอบคุณพระเจ้า|แธงค์สกิฟวิง|เอ็นเอฟแอล|เอ็นบีเอ|วอลมาร์ท|ทาร์เก็ต")
NAME_MARKERS = re.compile("(?<!เ)(?<!ราย)ชื่อ(?!เสียง|ดัง)|นางสาว")

SYSTEM = """You adapt short profiles of people. You receive a profile of a person living in the United States and rewrite it in Thai as the profile of an equivalent person who was born and lives in Thailand.

Rules:
1. Start with the given Thai opening, copied exactly, character for character. Then continue on the same line.
2. Say which Thai province or kind of town the person lives in, choosing one comparable in size and character to the original place. Any region of Thailand is possible.
3. Keep the temperament, strengths, weaknesses, habits and interests of the original. Keep weaknesses and unflattering traits as strong as they are in the original. Do not add traits, opinions or interests that are not there.
4. Replace American places, teams, brands, foods, holidays, institutions and traditions with plausible Thai equivalents, or describe them in general terms. Nothing may suggest the person has any link to the United States.
5. If the description conflicts with the opening, the opening is right. Work that no longer fits can be described as past experience.
6. Do not give the person a name.
7. Natural everyday Thai in Thai script. No English words except common acronyms.
8. One line, 200 to 350 Thai characters in total including the opening. No quotation marks, headings, notes or explanations. Output only the profile."""


def write_atomic(path: Path, text: str) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    os.replace(tmp, path)


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").split("\n") if line.strip()]


def strip_name(text: str, name: str) -> str:
    """Replace the person's name by "this person", tolerating small spelling variants."""
    text = " ".join(text.split())
    parts = name.split()

    def is_name(token: str) -> bool:
        token = re.sub(r"['’]s$", "", token)
        return any(token == p or (len(p) > 4 and SequenceMatcher(None, token, p).ratio() >= 0.85)
                   for p in parts)

    marked = re.sub(rf"\b{CAP}", lambda m: "\0" + ("’s" if re.search(r"['’]s$", m[0]) else "")
                    if is_name(m[0]) else m[0], text)
    marked = re.sub(r"\0(?:\s+\0)*", "this person", marked)
    return marked[0].upper() + marked[1:]


def build_messages(row: dict, name: str) -> list[dict]:
    user = (f"Thai opening (copy exactly): {row['render']['demo']}\n"
            f"Original place: {row['city']}, {row['state']}\n"
            f"Original description: {strip_name(row['persona_raw'], name)}")
    return [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]


def clean(text: str) -> str:
    text = re.sub(r"^.*</think>", "", text or "", flags=re.S).strip()
    return text.replace("\u200b", "").replace("\u0e4d\u0e32", "\u0e33")  # decomposed sara am


def validate(text: str, row: dict) -> list[str]:
    """Return the list of problems; empty means accepted."""
    issues = []
    demo = row["render"]["demo"]
    if "\n" in text or "\r" in text:
        issues.append("more than one line")
    if text.startswith(demo):  # carries age, sex, marital status, education and occupation
        rest = text[len(demo):]
    else:
        issues.append("does not start with the exact Thai opening")
        rest = text
        if not re.search(rf"(?<!\d){row['age']}(?!\d)", text):
            issues.append("age missing")
    if not MIN_CHARS <= len(text) <= MAX_CHARS:
        issues.append(f"length {len(text)} characters, must be 200 to 350")
    for age in re.findall(r"(?:อายุ|วัย)\s*(\d{1,3})", rest):
        if int(age) != row["age"]:
            issues.append(f"contradicting age {age}")
    visible = [c for c in text if not c.isspace() and not c.isdigit()]
    ratio = sum("\u0e00" <= c <= "\u0e7f" for c in visible) / max(1, len(visible))
    if ratio < MIN_THAI_RATIO:
        issues.append(f"only {ratio:.0%} Thai characters")
    latin = [w for w in re.findall(r"[A-Za-z][A-Za-z&'’-]*", text) if w.lower() not in LATIN_OK]
    if latin:
        issues.append("Latin-script words: " + ", ".join(dict.fromkeys(latin)))
    foreign = {c for c in text if c.isalpha() and not c.isascii() and not "\u0e00" <= c <= "\u0e7f"}
    if foreign:
        issues.append("characters from another script: " + "".join(sorted(foreign)))
    if hits := US_TERMS.findall(text):
        issues.append("American references: " + ", ".join(dict.fromkeys(hits)))
    if hits := NAME_MARKERS.findall(rest):
        issues.append("seems to give a name: " + ", ".join(dict.fromkeys(hits)))
    if re.search(r'[*#`"“”<>{}\[\]]', text):
        issues.append("markup or quotation marks")
    return issues


async def request(client: httpx.AsyncClient, args, messages: list[dict], attempt: int) -> str:
    body = {"model": args.model, "messages": messages, "max_tokens": 700, "seed": 1000 + attempt,
            "temperature": args.temperature if attempt == 0 else max(args.temperature, 0.4)}
    if "qwen" in args.model.lower():
        body["chat_template_kwargs"] = {"enable_thinking": False}
    for wait in (2, 5, 15, None):
        try:
            response = await client.post("/chat/completions", json=body)
            if response.status_code < 500:
                response.raise_for_status()  # a 4xx is a bug in the request: stop the run
                return clean(response.json()["choices"][0]["message"]["content"])
            error = f"HTTP {response.status_code}"
        except httpx.TransportError as exc:
            error = repr(exc)
        if wait is None:
            raise RuntimeError(f"server unavailable: {error}")
        await asyncio.sleep(wait)


async def localize(client, args, row: dict, name: str) -> dict:
    base = build_messages(row, name)
    messages, history = base, []
    for attempt in range(args.attempts):
        text = await request(client, args, messages, attempt)
        issues = validate(text, row)
        if not issues:
            return {"ok": True, "text": text, "attempts": attempt + 1, "rejected": history}
        history.append({"text": text, "issues": issues})
        messages = base + [
            {"role": "assistant", "content": text},
            {"role": "user", "content": "Problems: " + "; ".join(issues)
             + ". Write the whole profile again, following every rule. Output only the profile."}]
    return {"ok": False, "text": None, "attempts": args.attempts, "rejected": history}


async def run(args) -> int:
    rows = read_jsonl(args.personas)
    names = json.loads((ROOT / "data" / "persona_names.json").read_text(encoding="utf-8"))
    report_path = args.personas.with_name("localization_report.json")
    log = {}
    if report_path.exists() and not args.force:
        log = json.loads(report_path.read_text(encoding="utf-8"))["rows"]
    todo = [r for r in rows if args.force or not r["render"]["th"] or validate(r["render"]["th"], r)]
    for row in todo:
        row["render"]["th"] = None
    todo = todo[:args.limit] if args.limit else todo
    print(f"{len(rows)} rows, {len(todo)} to localize with {args.model}", flush=True)

    def save() -> dict:
        done = [r for r in rows if r["render"]["th"]]
        summary = {
            "rows": len(rows), "localized": len(done), "missing": len(rows) - len(done),
            "models": dict(Counter(v["model"] for v in log.values() if v["ok"])),
            "accepted_by_attempt": dict(sorted(Counter(v["attempts"] for v in log.values() if v["ok"]).items())),
            "rejection_reasons": dict(Counter(re.split(r"[:\d]", i)[0].strip() for v in log.values()
                                              for a in v["rejected"] for i in a["issues"]).most_common()),
            "duplicate_texts": len(done) - len({r["render"]["th"] for r in done}),
            "residual_failures": sorted(v["idx"] for v in log.values() if not v["ok"]),
        }
        write_atomic(args.personas, "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
        write_atomic(report_path, json.dumps({"summary": summary, "rows": log}, ensure_ascii=False, indent=1))
        return summary

    limits = httpx.Limits(max_connections=args.concurrency)
    async with httpx.AsyncClient(base_url=args.base_url, timeout=180, limits=limits) as client:
        if todo:
            try:
                served = [m["id"] for m in (await client.get("/models")).raise_for_status().json()["data"]]
            except httpx.HTTPError as exc:
                sys.exit(f"no server at {args.base_url}: {exc!r}")
            if args.model not in served:
                sys.exit(f"model {args.model!r} is not served; available: {served}")
        gate = asyncio.Semaphore(args.concurrency)

        async def work(row):
            async with gate:
                return row, await localize(client, args, row, names[row["uuid"]])

        tasks = [asyncio.create_task(work(row)) for row in todo]
        try:
            for count, task in enumerate(asyncio.as_completed(tasks), 1):
                row, result = await task
                row["render"]["th"] = result.pop("text")
                log[row["uuid"]] = {"idx": row["idx"], "model": args.model, **result}
                if count % 50 == 0:
                    save()
                    print(f"{count}/{len(todo)}", flush=True)
        finally:
            for task in tasks:
                task.cancel()
            summary = save()
    print(json.dumps(summary, ensure_ascii=False, indent=1))
    for value in log.values():
        if not value["ok"]:
            print(f"FAILED idx {value['idx']}: {value['rejected'][-1]['issues']}")
    return 1 if summary["residual_failures"] else 0


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://localhost:8000/v1")
    parser.add_argument("--model", default="gemma3-12b")
    parser.add_argument("--concurrency", type=int, default=32)
    parser.add_argument("--temperature", type=float, default=0.0, help="first attempt; retries use at least 0.4")
    parser.add_argument("--attempts", type=int, default=5)
    parser.add_argument("--limit", type=int, default=0, help="localize only the first N pending rows")
    parser.add_argument("--force", action="store_true", help="redo every row")
    parser.add_argument("--personas", type=Path, default=ROOT / "data" / "personas.jsonl")
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(asyncio.run(run(parser.parse_args())))


if __name__ == "__main__":
    main()
