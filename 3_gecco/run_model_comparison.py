#!/usr/bin/env python3
"""Compare three OpenRouter models with the saved local-Qwen routing follow-up."""

import argparse
from collections import Counter
from dataclasses import asdict
import json
from pathlib import Path
from statistics import mean
from time import perf_counter

from run_doomsday import LOOKBACK_DAYS, PANELS, PARENT_RULE, ROOT, normalize, write_json
from run_routing_followup import NEW_EVENTS, PREVIOUS_GENOME, REVISIT, TEST_SEEDS, run_panel

from backend.data import load_events
from backend.diagnostics import SupportSettings
from backend.experiment import effects, pairs, partitions, usage_total
from backend.metrics import MetricSettings
from backend.openrouter import ModelSettings, OpenRouter
from backend.policies import Calibration
from backend.simulation import SimulationSettings, replay
from backend.trace import TraceStore


MODELS = {
    "deepseek": ("deepseek/deepseek-v4.1-flash-1214", "fireworks", 0.0, "none"),
    "glm": ("z-ai/glm-5.3-flash", "z-ai/fp8", 0.0, "minimal"),
    "luna": ("openai/gpt-6-luna", "openai", None, "none"),
}
ARMS = {"entropy": ("entropy", 2, None), "windowed_rank": ("windowed_rank", 2, PREVIOUS_GENOME)}
BASELINE = "qwen_local"
DRAW_COUNT = 5000


def selected_rows(panel, event_ids):
    return {"rows": [row for row in panel["rows"] if row["event_id"] in event_ids]}


def summarize(panel):
    rows = panel["rows"]
    return {
        **{key: mean(row[key] for row in rows)
           for key in ("group_loss", "system_loss", "fitness", "subtree_jsd", "reply_wasserstein")},
        "mean_log_volume_error": mean(mean(row["counts"][kind]["log_error"]
                                            for kind in ("comment", "reply")) for row in rows),
        "usage": usage_total(row["usage"] for row in rows),
    }


def compare(results, event_ids):
    panels = {name: {arm: selected_rows(result[arm], event_ids) for arm in ARMS}
              for name, result in results.items()}
    return {
        "summary": {name: {arm: summarize(panel) for arm, panel in arms.items()}
                    for name, arms in panels.items()},
        "models_vs_qwen": {
            name: {arm: effects(pairs(panel, panels[BASELINE][arm]), DRAW_COUNT)
                   for arm, panel in arms.items()}
            for name, arms in panels.items() if name != BASELINE
        },
        "windowed_vs_entropy": {
            name: effects(pairs(arms["windowed_rank"], arms["entropy"]), DRAW_COUNT)
            for name, arms in panels.items()
        },
    }


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--csv", type=Path, default=ROOT / "data/deedy_x_replies_labeled_2026-12-31.csv")
    cli.add_argument("--reference", type=Path, default=ROOT / "3_gecco/runs/routing-followup/report.json")
    cli.add_argument("--output", type=Path, required=True)
    cli.add_argument("--workers", type=int, default=6)
    args = cli.parse_args()
    if args.workers < 1:
        cli.error("workers must be positive")
    start = perf_counter()
    reference = json.loads(args.reference.read_text(encoding="utf-8"))
    dataset, _ = normalize(args.csv, (*PANELS, *NEW_EVENTS))
    recorded_dataset = json.loads(args.reference.with_name("dataset.json").read_text(encoding="utf-8"))
    if dataset != recorded_dataset:
        raise ValueError("the normalized input differs from the saved Qwen follow-up")

    args.output.mkdir(parents=True, exist_ok=False)
    dataset_path = args.output / "dataset.json"
    write_json(dataset_path, dataset)
    events = load_events(dataset_path, LOOKBACK_DAYS)
    metrics = MetricSettings(min_authors=3)
    support = SupportSettings(min_replies=4, min_roots=4, min_test_events=5)
    panels = partitions(events, metrics, study=True, support=support)
    simulation = SimulationSettings(slots=48)
    calibration = Calibration.fit(panels["calibration"], metrics.high_activity, simulation.max_text)

    settings = {
        name: ModelSettings(model=model, provider=provider, max_output_tokens=384,
                            prompt_price_per_million=0.45, completion_price_per_million=1.60,
                            temperature=temperature, reasoning_effort=effort, system_suffix=PARENT_RULE)
        for name, (model, provider, temperature, effort) in MODELS.items()
    }
    test_events = panels["test"]
    calls_per_model = len(test_events) * len(TEST_SEEDS) * sum(arm[1] for arm in ARMS.values())
    config = {"qwen_reference": str(args.reference), "qwen_model": reference["configuration"]["model"],
              "event_ids": [event.id for event in test_events], "revisited_event": REVISIT,
              "rollout_seeds": TEST_SEEDS, "simulation": asdict(simulation), "metrics": asdict(metrics),
              "arms": ARMS, "models": {name: asdict(setting) for name, setting in settings.items()},
              "planned_calls": len(settings) * calls_per_model,
              "estimated_max_cost_usd": calls_per_model * sum(s.estimate_per_call for s in settings.values())}
    write_json(args.output / "config.json", config)
    print(f"Planned {config['planned_calls']} calls at a configured cap of "
          f"${config['estimated_max_cost_usd']:.2f}.", flush=True)

    results = {BASELINE: {arm: reference["test"][arm] for arm in ARMS}}
    with TraceStore(args.output / "trace.sqlite") as store:
        for name, setting in settings.items():
            api = OpenRouter(setting, ROOT / ".env")
            tagged = {f"{name}/{arm}": config for arm, config in ARMS.items()}
            evaluated = run_panel(tagged, test_events, TEST_SEEDS, calibration, simulation,
                                  metrics, store, api, workers=args.workers)
            results[name] = {arm: evaluated[f"{name}/{arm}"] for arm in ARMS}
            usage = usage_total(panel["usage"] for panel in results[name].values())
            print(name, "allocations", usage["calls"], "fallbacks", usage["failures"],
                  usage["fallback_reasons"], flush=True)

        checked = [replay(store, rollout_id)
                   for rollout_id, in store.db.execute("SELECT id FROM rollouts")]
        actual_models = Counter(store.db.execute("""
            SELECT json_extract(entry, '$.usage.model'), json_extract(entry, '$.usage.provider')
            FROM decisions WHERE json_extract(entry, '$.route') = 'llm'
        """))
    actual_calls = sum(item["usage"]["calls"] for item in checked)
    if actual_calls != config["planned_calls"] or not all(item["complete"] for item in checked):
        raise RuntimeError("the replayed ledger does not match the planned model comparison")
    verification = {
        "replayed_rollouts": len(checked), "replayed_decisions": sum(item["decisions"] for item in checked),
        "api_calls": actual_calls, "wall_seconds": perf_counter() - start,
        "usage": usage_total(item["usage"] for item in checked),
        "reported_models": [{"model": model, "provider": provider, "calls": count}
                            for (model, provider), count in actual_models.items()],
    }
    print(json.dumps(verification), flush=True)
    write_json(args.output / "report.json", {
        "configuration": config, "verification": verification, "test": results,
        "fresh_events": compare(results, {event.id for event in test_events if event.id != REVISIT}),
        "doomsday": compare(results, {REVISIT}),
    })


if __name__ == "__main__":
    main()
