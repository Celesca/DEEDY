#!/usr/bin/env python3
"""Run the GLM budget sweep on an eligible launch window from every X topic."""

import argparse
from collections import Counter
import csv
from dataclasses import asdict, replace
from pathlib import Path
import re
from time import perf_counter

from run_budget_fidelity import (BUDGETS, OBJECTIVES, ROLLOUT_SEEDS, summarize_budget_panel,
                                 verify_rollouts)
from run_doomsday import LOOKBACK_DAYS, PARENT_RULE, ROOT, normalize, write_json
from run_model_comparison import MODELS, summarize
from run_routing_followup import run_panel

from backend.data import event_time, load_event, load_events
from backend.metrics import MetricSettings
from backend.openrouter import ModelSettings, OpenRouter
from backend.policies import Calibration
from backend.simulation import SimulationSettings
from backend.trace import TraceStore


# Reuse the windowed controller with a fixed, untrained ABM entropy score.
ENTROPY_GENOME = (0.0,) * 6 + (1.0,) * 3 + (0.0,)
MIN_COMMENTS = 4
MIN_REPLIES = 4


def coverage(event, metrics):
    rows = event.day(1)
    comments = sum(row.parent == row.seed_id for row in rows)
    authors_by_cohort = Counter(
        event.cohort(actor, metrics.high_activity) for actor in {row.actor for row in rows}
    )
    return {"comments": comments, "replies": len(rows) - comments,
            "authors_by_cohort": dict(authors_by_cohort), "seed_posts": len(event.seeds)}


def qualifies(support, metrics):
    return (support["seed_posts"] > 0 and support["comments"] >= MIN_COMMENTS
            and support["replies"] >= MIN_REPLIES
            and max(support["authors_by_cohort"].values(), default=0) >= metrics.min_authors)


def all_topic_dataset(csv_path, metrics):
    with csv_path.open(encoding="utf-8-sig", newline="") as source:
        rows = list(csv.DictReader(source))
    topic_ids = {
        topic: re.sub(r"[^a-z0-9]+", "-", topic.lower()).strip("-")
        for topic in sorted({row["topic"] for row in rows})
    }
    if len(set(topic_ids.values())) != len(topic_ids):
        raise ValueError("topic slugs must be unique")
    roots = sorted((row for row in rows if row["hidden"] == "False" and row["depth"] == "0"),
                   key=lambda row: (event_time(row["created_at"]), row["id"]))
    candidates = [("test", row["id"], row["topic"], row["id"]) for row in roots]
    normalized, audit = normalize(csv_path, candidates)
    selected, candidate_support = {}, {}
    for record in normalized["events"]:
        source_id = record["event_id"]
        topic = audit["coverage"][source_id]["topic"]
        event = load_event(record, LOOKBACK_DAYS)
        support = coverage(event, metrics)
        eligible = qualifies(support, metrics)
        candidate_support[source_id] = {"topic": topic, "eligible": eligible, **support}
        if eligible and topic not in selected:
            selected[topic] = record
    missing = sorted(set(topic_ids) - selected.keys())
    if missing:
        raise ValueError(f"no eligible launch window for: {', '.join(missing)}")

    chosen, topic_audit = [], {}
    for topic, event_id in topic_ids.items():
        record = selected[topic]
        source_id = record["event_id"]
        chosen.append(dict(record, event_id=event_id))
        topic_audit[event_id] = {**audit["coverage"][source_id], **candidate_support[source_id]}
    return {"events": chosen}, {
        "csv_records": len(rows), "topic_count": len(topic_ids), "coverage": topic_audit,
        "candidate_anchors": candidate_support,
        "window_rule": "Earliest eligible visible seed post, score its first 24 hours",
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--csv", type=Path, default=ROOT / "data/deedy_x_replies_labeled_2026-12-31.csv")
    cli.add_argument("--output", type=Path, required=True)
    cli.add_argument("--abm-only", action="store_true", help="audit every topic and score zero calls offline")
    cli.add_argument("--workers", type=int, default=24)
    args = cli.parse_args()
    if args.workers < 1:
        cli.error("workers must be positive")

    start = perf_counter()
    metrics = MetricSettings(min_authors=3)
    dataset, audit = all_topic_dataset(args.csv, metrics)
    args.output.mkdir(parents=True, exist_ok=False)
    dataset_path = args.output / "dataset.json"
    write_json(dataset_path, dataset)
    write_json(args.output / "audit.json", audit)
    events = load_events(dataset_path, LOOKBACK_DAYS)
    calibrations = {
        event.id: Calibration.fit(
            [replace(other, split="calibration") for other in events if other.id != event.id],
            metrics.high_activity,
        )
        for event in events
    }
    sim = SimulationSettings(slots=BUDGETS[-1], warmup_days=0)
    model, provider, temperature, effort = MODELS["glm"]
    settings = ModelSettings(model=model, provider=provider, max_output_tokens=384,
                             prompt_price_per_million=0.20, completion_price_per_million=0.60,
                             temperature=temperature, reasoning_effort=effort, system_suffix=PARENT_RULE)
    budgets = (0,) if args.abm_only else BUDGETS
    planned = len(events) * len(ROLLOUT_SEEDS) * sum(budgets)
    config = {
        "budgets": budgets, "rollout_seeds": ROLLOUT_SEEDS, "event_ids": [e.id for e in events],
        "window_rule": audit["window_rule"], "simulation": asdict(sim), "metrics": asdict(metrics),
        "calibration": "Retrospective leave-one-topic-out; no target-topic text used for templates",
        "routing_rule": "Windowed rank with one call per window and a fixed ABM entropy score",
        "genome": ENTROPY_GENOME, "model": asdict(settings) if planned else None,
        "planned_calls": planned, "estimated_cost_at_caps_usd": planned * settings.estimate_per_call,
        "pareto_objectives": OBJECTIVES,
    }
    write_json(args.output / "config.json", config)
    print(f"{len(events)} topics, {planned} calls, cost cap ${config['estimated_cost_at_caps_usd']:.2f}.",
          flush=True)
    api = OpenRouter(settings, ROOT / ".env") if planned else None
    panels = {}
    with TraceStore(args.output / "trace.sqlite") as store:
        for budget in budgets:
            name = f"k{budget}"
            arm = ("windowed_rank", budget, ENTROPY_GENOME) if budget else ("abm", 0, None)
            panels[budget] = run_panel({name: arm}, events, ROLLOUT_SEEDS, None, sim, metrics,
                                       store, api, workers=args.workers,
                                       calibration_for_event=calibrations)[name]
            usage = panels[budget]["usage"]
            print(f"K={budget}: {usage['calls']} calls, {usage['failures']} fallbacks.", flush=True)
            write_json(args.output / "completed_budgets.json", panels)
            if budget and usage["calls"] == usage["failures"]:
                raise RuntimeError(f"all {usage['calls']} allocated calls fell back at K={budget}")
        verification = verify_rollouts(store, panels, planned, model)

    topic_ids = set(config["event_ids"])
    verification["wall_seconds"] = perf_counter() - start
    result = {"configuration": config, "verification": verification, "test": panels}
    if args.abm_only:
        rows = panels[0]["rows"]
        result["all_topics"] = summarize({"rows": rows})
        result["topics"] = {
            event.id: summarize({"rows": [row for row in rows if row["event_id"] == event.id]})
            for event in events
        }
    else:
        result["all_topics"] = summarize_budget_panel(panels, topic_ids)
        result["topics"] = {event.id: summarize_budget_panel(panels, {event.id}) for event in events}
    write_json(args.output / "report.json", result)
    print(f"Verified {verification['rollouts']} rollouts and {verification['calls']} calls.", flush=True)


if __name__ == "__main__":
    main()
