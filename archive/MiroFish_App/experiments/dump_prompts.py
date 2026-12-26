"""Render the exact prompts used in the paper's runs and verify them against the logs.

Each prompt is rebuilt with the runner's own build_prompt for one logged call
and checked against that call's prompt_sha256, so the published text is
provably the text that was sent. Judge prompts contain authentic comments,
which are replaced by placeholders after verification.

Usage (from MiroFish_App/): python -m experiments.dump_prompts --out ../docs/part1/prompts.md
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from archive.MiroFish_App.experiments import run_llm_exp123 as e123
from archive.MiroFish_App.experiments import run_llm_exp45 as e45
from archive.MiroFish_App.experiments import run_llm_judge_exp45 as judge

APP = Path(__file__).parents[1]
DATA = APP.parent / "archive/1_data-prep/apify/data"
RESULTS = APP / "result_rerun"


def logged_hashes(name: str, key_field: str) -> dict[str, str]:
    return {r[key_field]: r["prompt_sha256"] for r in map(json.loads, (RESULTS / name).open(encoding="utf-8"))}


def block(title: str, system: str, user: str, verified: bool) -> str:
    status = "verified against the run log (SHA-256 match)" if verified else "NOT verified"
    return f"### {title}\n\n_{status}_\n\n**System**\n\n```text\n{system}\n```\n\n**User**\n\n```text\n{user}\n```\n"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=APP.parent / "docs" / "part1" / "prompts.md")
    args = parser.parse_args()
    sections, failures = [], 0

    campaigns = e123.load_campaigns(DATA / "campaign_sentiment_summary_full.csv",
                                    DATA / "social_comments_crawled.jsonl",
                                    DATA / "campaign_sentiment_analysis.jsonl")
    campaign = next(c for c in campaigns if c.name == "Parameter Gelato")
    hashes = logged_hashes("llm_exp123_calls.jsonl", "job_key")
    sections.append("## Experiments 1–3 (12 reactions per call; Parameter Gelato, seed 1, DeepSeek)\n")
    for condition in e123.CONDITIONS:
        job = e123.Job(model=e123.PRIMARY_MODEL, condition=condition, campaign=campaign, seed=1)
        system, user = e123.build_prompt(job, 12)
        ok = hashes.get(job.key) == e123.prompt_hash(system, user)
        failures += not ok
        sections.append(block(f"Condition `{condition}`", system, user, ok))

    scenarios = e45.load_scenarios(APP / "experiments" / "exp45_scenarios.json")
    hashes = logged_hashes("llm_exp45_calls.jsonl", "job_key")
    jobs = {job.key: job for job in e45.build_jobs([e45.PRIMARY_MODEL], scenarios, 1)}
    sections.append("## Experiments 4–5 (eight agents per call; Parameter Gelato, seed 1, DeepSeek)\n")
    wanted = [("exp4_social_mechanism", "interest", "post_affiliation_proxy", "baseline"),
              ("exp5_application", "interest", "post_affiliation_proxy", "clarity_frame")]
    for experiment, feed, network, variant in wanted:
        job = next(j for j in jobs.values() if j.experiment == experiment and j.feed == feed
                   and j.network == network and j.variant == variant and j.scenario.name == "Parameter Gelato")
        system, user = e45.build_prompt(job, 8)
        ok = hashes.get(job.key) == e45.prompt_hash(system, user)
        failures += not ok
        sections.append(block(f"`{experiment}` · {feed}/{network} · {variant}", system, user, ok))

    pairs = judge.build_pairs(RESULTS / "llm_exp45_calls.jsonl", DATA / "social_comments_crawled.jsonl",
                              APP / "experiments" / "exp45_scenarios.json")
    hashes = logged_hashes("llm_judge_exp45_calls.jsonl", "call_key")
    job = judge.JudgeJob(pairs[0], 0)
    system, user = judge.build_prompt(job)
    ok = hashes.get(job.key) == judge.prompt_hash(system, user)
    failures += not ok
    user = user.replace(job.pair.real_text, "<authentic comment withheld>")
    user = user.replace(job.pair.synthetic_text, "<synthetic reaction>")
    sections.append("## Blinded judge (GLM-5.3-Flash; comment texts replaced by placeholders after verification)\n")
    sections.append(block(f"Pair `{job.pair.pair_id}`, orientation 0", system, user, ok))

    header = ("# Prompts\n\nExact prompts sent in the paper's runs, rebuilt with each runner's "
              "`build_prompt` and checked against the logged `prompt_sha256`. Other campaigns, seeds, "
              "and conditions differ only in the scenario fields and persona sample.\n\n")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(header + "\n".join(sections), encoding="utf-8")
    print(f"wrote {args.out}; {failures} prompt(s) failed verification")


if __name__ == "__main__":
    main()
