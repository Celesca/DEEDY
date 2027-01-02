#!/usr/bin/env python3
"""Sweep the fraction of scored slots routed to GLM 5.3 Flash."""

import argparse
from collections import Counter
from dataclasses import asdict
from pathlib import Path
from statistics import mean
from time import perf_counter

from run_doomsday import LOOKBACK_DAYS, PANELS, PARENT_RULE, ROOT, normalize, write_json
from run_model_comparison import MODELS, selected_rows, summarize
from run_routing_followup import (DEVELOPMENT_SEEDS, NEW_EVENTS, PREVIOUS_GENOME, REVISIT,
                                  run_panel)

from backend.data import load_events
from backend.diagnostics import SupportSettings
from backend.experiment import effects, pairs, partitions, usage_total
from backend.metrics import MetricSettings
from backend.openrouter import ModelSettings, OpenRouter
from backend.policies import Calibration
from backend.simulation import SimulationSettings, replay
from backend.trace import TraceStore


BUDGETS = (0, 2, 4, 8, 12, 24, 36, 48)
ROLLOUT_SEEDS = DEVELOPMENT_SEEDS
DRAW_COUNT = 5000
OBJECTIVES = ("calls", "group_loss", "system_loss")


def pareto_budgets(points):
    def dominates(left, right):
        return (all(left[key] <= right[key] for key in OBJECTIVES)
                and any(left[key] < right[key] for key in OBJECTIVES))

    return [point["calls"] for point in points
            if not any(dominates(other, point) for other in points)]


def knee_candidate(losses):
    """Check for a Kneedle-style bend on raw, decreasing grid points at S=1."""
    if any(right > left + 1e-12 for left, right in zip(losses, losses[1:])):
        return {"calls": None, "reason": "nonmonotone_raw_curve"}
    improvement = losses[0] - losses[-1]
    if improvement <= 1e-12:
        return {"calls": None, "reason": "flat_curve"}
    span = BUDGETS[-1] - BUDGETS[0]
    difference = [(losses[0] - loss) / improvement - (budget - BUDGETS[0]) / span
                  for budget, loss in zip(BUDGETS, losses)]
    threshold_drop = 1 / (len(BUDGETS) - 1)
    peaks = [i for i in range(1, len(difference) - 1)
             if difference[i] > difference[i - 1] and difference[i] >= difference[i + 1]]
    for peak, stop in zip(peaks, [*peaks[1:], len(difference)]):
        if min(difference[peak:stop]) < difference[peak] - threshold_drop:
            return {"calls": BUDGETS[peak], "reason": "difference_peak"}
    return {"calls": None, "reason": "no_supported_difference_peak"}


def check_knee(panels, event_ids):
    def curve(allowed_events, seeds):
        return [mean(row["fitness"] for row in panels[budget]["rows"]
                     if row["event_id"] in allowed_events and row["seed"] in seeds)
                for budget in BUDGETS]

    pooled = knee_candidate(curve(event_ids, ROLLOUT_SEEDS))
    by_seed = {seed: knee_candidate(curve(event_ids, (seed,))) for seed in ROLLOUT_SEEDS}
    leave_one_out = {event: knee_candidate(curve(event_ids - {event}, ROLLOUT_SEEDS))
                     for event in sorted(event_ids) if len(event_ids) > 1}
    stable = (pooled["calls"] is not None and len(event_ids) > 1
              and all(item["calls"] == pooled["calls"]
                      for item in [*by_seed.values(), *leave_one_out.values()]))
    return {"pooled": pooled, "by_seed": by_seed, "leave_one_event_out": leave_one_out,
            "stable_calls": pooled["calls"] if stable else None}


def summarize_budget_panel(panels, event_ids):
    selected = {budget: selected_rows(panel, event_ids) for budget, panel in panels.items()}
    points = []
    for budget, panel in selected.items():
        summary = summarize(panel)
        summary["calls"] = budget
        summary["routing_triggers"] = dict(sum((Counter(row["routing_triggers"]) for row in panel["rows"]),
                                               Counter()))
        summary["mean_comments"] = mean(row["counts"]["comment"]["simulated"] for row in panel["rows"])
        summary["mean_replies"] = mean(row["counts"]["reply"]["simulated"] for row in panel["rows"])
        points.append(summary)
    return {
        "points": points, "pareto_calls": pareto_budgets(points),
        "knee": check_knee(selected, event_ids),
        "gains_vs_abm": {budget: effects(pairs(panel, selected[0]), DRAW_COUNT)
                         for budget, panel in selected.items()},
    }


def verify_rollouts(store, panels, planned, selected_model):
    model_providers = Counter()
    decisions = 0
    calls = 0
    for budget, panel in panels.items():
        for row in panel["rows"]:
            identifier = row["rollout_id"]
            result = replay(store, identifier)
            if not result["complete"] or result["usage"]["calls"] != budget:
                raise RuntimeError(f"invalid replay or quota for {identifier}")
            decisions += result["decisions"]
            calls += result["usage"]["calls"]
            triggers = Counter(rank=0, window_deadline=0, global_quota=0)
            _, _, entries = store.read(identifier)
            for entry in entries:
                if entry["route"] != "llm":
                    continue
                usage = entry["usage"]
                model_providers[usage["model"], usage["provider"]] += 1
                if usage["model"] is not None and usage["model"] != selected_model:
                    raise RuntimeError(f"unexpected model reported for {identifier}")
                if entry["score"] is not None:
                    triggers["rank"] += 1
                elif entry["calls_left_before"] == result["decisions"] - entry["position"]:
                    triggers["global_quota"] += 1
                else:
                    triggers["window_deadline"] += 1
            row["routing_triggers"] = dict(triggers)
    if calls != planned:
        raise RuntimeError(f"planned {planned} calls but replayed {calls}")
    return {"rollouts": sum(len(panel["rows"]) for panel in panels.values()),
            "decisions": decisions, "calls": calls,
            "usage": usage_total(panel["usage"] for panel in panels.values()),
            "reported_models": [{"model": model, "provider": provider, "calls": count}
                                for (model, provider), count in model_providers.items()]}


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--csv", type=Path, default=ROOT / "data/deedy_x_replies_labeled_2026-12-31.csv")
    cli.add_argument("--output", type=Path, required=True)
    args = cli.parse_args()
    start = perf_counter()
    args.output.mkdir(parents=True, exist_ok=False)
    dataset, audit = normalize(args.csv, (*PANELS, *NEW_EVENTS))
    dataset_path = args.output / "dataset.json"
    write_json(dataset_path, dataset)
    write_json(args.output / "audit.json", audit)
    events = load_events(dataset_path, LOOKBACK_DAYS)
    metrics = MetricSettings(min_authors=3)
    partitions_ = partitions(events, metrics, study=True,
                             support=SupportSettings(min_replies=4, min_roots=4, min_test_events=5))
    test = partitions_["test"]
    sim = SimulationSettings(slots=BUDGETS[-1])
    calibration = Calibration.fit(partitions_["calibration"], metrics.high_activity, sim.max_text)
    model, provider, temperature, effort = MODELS["glm"]
    settings = ModelSettings(model=model, provider=provider, max_output_tokens=384,
                             prompt_price_per_million=0.20, completion_price_per_million=0.60,
                             temperature=temperature, reasoning_effort=effort, system_suffix=PARENT_RULE)
    planned = len(test) * len(ROLLOUT_SEEDS) * sum(BUDGETS)
    config = {"budgets": BUDGETS, "rollout_seeds": ROLLOUT_SEEDS, "model": asdict(settings),
              "simulation": asdict(sim), "metrics": asdict(metrics), "genome": PREVIOUS_GENOME,
              "event_ids": [event.id for event in test], "revisited_event": REVISIT,
              "planned_calls": planned, "estimated_cost_at_caps_usd": planned * settings.estimate_per_call,
              "pareto_objectives": OBJECTIVES}
    write_json(args.output / "config.json", config)
    print(f"Planned {planned} calls at a configured cap of ${config['estimated_cost_at_caps_usd']:.2f}.",
          flush=True)
    api = OpenRouter(settings, ROOT / ".env")
    results = {}
    with TraceStore(args.output / "trace.sqlite") as store:
        for budget in BUDGETS:
            name = f"k{budget}"
            arm = ("windowed_rank", budget, PREVIOUS_GENOME) if budget else ("abm", 0, None)
            results[budget] = run_panel({name: arm}, test, ROLLOUT_SEEDS, calibration, sim,
                                        metrics, store, api, workers=len(test) * len(ROLLOUT_SEEDS))[name]
            usage = results[budget]["usage"]
            print(f"K={budget} complete, {usage['calls']} calls, {usage['failures']} fallbacks.", flush=True)
            write_json(args.output / "completed_budgets.json", results)
            if budget and usage["calls"] == usage["failures"]:
                raise RuntimeError(f"all {usage['calls']} allocated calls fell back at K={budget}")

        verification = verify_rollouts(store, results, planned, model)

    comparison_events = {event.id for event in test if event.id != REVISIT}
    verification["wall_seconds"] = perf_counter() - start
    write_json(args.output / "report.json", {
        "configuration": config, "verification": verification, "test": results,
        "comparison_events": summarize_budget_panel(results, comparison_events),
        "doomsday": summarize_budget_panel(results, {REVISIT}),
    })
    print(f"Verified {verification['rollouts']} rollouts and {verification['calls']} calls.", flush=True)


if __name__ == "__main__":
    main()
