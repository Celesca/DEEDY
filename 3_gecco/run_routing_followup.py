#!/usr/bin/env python3
"""Compare call timing policies on new X topics and revisit Avengers: Doomsday."""

import argparse
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import asdict, replace
from itertools import product
from pathlib import Path
from queue import Empty, Queue
from statistics import mean
from time import perf_counter

from run_doomsday import (LOOKBACK_DAYS, PANELS, PARENT_RULE, ROOT, LocalQwen, normalize,
                          write_json)

from backend.data import load_events
from backend.diagnostics import SupportSettings, observed_support
from backend.experiment import (StudySettings, effects, evaluate as evaluate_arm, joint_claim,
                                pairs, partitions, usage_total)
from backend.metrics import MetricSettings, score
from backend.policies import Calibration
from backend.simulation import SimulationSettings, replay, rollout
from backend.trace import TraceStore


PREVIOUS_GENOME = (
    -1.7065859058257011, 0.173765099661622, 1.4810534322162079,
    -0.41568666060498893, 0.6167144570642158, -1.799818405804011,
    -1.2803179454918894, 0.2968080744929904, -0.016495516403719712, 0.08462400998849917,
)
NEW_EVENTS = (
    ("test", "unitedhealthcare", "UnitedHealthcare CEO shooting", "t_7e2a00d03f6cb53f"),
    ("test", "pope-leo", "Election of Pope Leo XIV", "t_84d5e471e7f97866"),
    ("test", "jensen-huang", "Jensen Huang affair", "t_c0237da7cbcb34fb"),
    ("test", "astra-launch", "GPT-6.3 Astra launch", "t_6f577e125b2dcc4b"),
)
REVISIT = PANELS[-1][1]
DEVELOPMENT_SEEDS = (17, 29)
TEST_SEEDS = (17, 29, 53)
VOLUME_WEIGHT = 0.10
ENDPOINT_GUARDS = StudySettings(2, 6, TEST_SEEDS, (41, 97), bootstrap_draws=5000)
ACTIVATION_SEEDS = (*TEST_SEEDS, 61, 71, 83, 97, 101, 113, 127, 131, 149)
FIXED_SLOT_GRID = (24, 36, 48, 60, 72, 96, 120, 144)


class BatchedQwen(LocalQwen):
    """Batch requests from independent rollouts without sharing their timelines."""

    def __init__(self, checkpoint, batch_size):
        super().__init__(checkpoint)
        self.batch_size = batch_size
        self.tokenizer.padding_side = "left"
        self.requests = Queue()
        self.batch_count = 0

    def cached_generation(self, messages):
        future = Future()
        self.requests.put((messages, future))
        return future.result()

    def generate_batch(self, prompts):
        batch = self.tokenizer.apply_chat_template(
            prompts, tokenize=True, add_generation_prompt=True, padding=True,
            return_dict=True, return_tensors="pt",
        ).to(self.device)
        lengths = batch.attention_mask.sum(dim=1).tolist()
        start = perf_counter()
        with self.torch.inference_mode():
            output = self.model.generate(
                **batch, max_new_tokens=self.settings.max_output_tokens, do_sample=False,
            )[:, batch.input_ids.shape[-1]:].tolist()
        self.generation_seconds += perf_counter() - start
        self.batch_count += 1
        stop_ids = self.model.generation_config.eos_token_id
        stop_ids = {stop_ids} if isinstance(stop_ids, int) else set(stop_ids)
        for tokens, prompt_tokens in zip(output, lengths):
            end = next((index + 1 for index, token in enumerate(tokens) if token in stop_ids), None)
            tokens = tokens[:end]
            self.raw_prompt_tokens += prompt_tokens
            self.raw_completion_tokens += len(tokens)
            text = self.tokenizer.decode(tokens, skip_special_tokens=True).strip()
            if text.startswith("```") and text.endswith("```") and "\n" in text:
                text = text.split("\n", 1)[1][:-3].strip()
            yield text, prompt_tokens, len(tokens), None if end else "incomplete_response"

    def drain_requests(self):
        pending = {}
        while len(pending) < self.batch_size:
            try:
                messages, future = self.requests.get(timeout=0.025)
            except Empty:
                break
            key = tuple(message["content"] for message in messages)
            if key in self.cache:
                future.set_result(self.cache[key])
            else:
                pending.setdefault(key, (messages, []))[1].append(future)
        if not pending:
            return
        try:
            responses = list(self.generate_batch([messages for messages, _ in pending.values()]))
            if len(responses) != len(pending):
                raise RuntimeError("model batch returned the wrong number of responses")
        except Exception as exc:
            for _, futures in pending.values():
                for future in futures:
                    future.set_exception(exc)
            return
        old_count = len(self.cache)
        for (key, (_, futures)), result in zip(pending.items(), responses):
            self.cache[key] = result
            for future in futures:
                future.set_result(result)
        if len(self.cache) // 32 > old_count // 32:
            print(f"Completed {len(self.cache)} unique prompts.", flush=True)


class RolloutBuffer:
    """Collect one simulator ledger before committing it to the main SQLite trace."""

    def __init__(self):
        self.manifest = None
        self.entries = []

    def begin(self, manifest):
        self.manifest = manifest
        return 0

    def append(self, identifier, position, entry):
        self.entries.append(entry)

    def finish(self, identifier):
        pass

    def commit(self, store):
        identifier = store.begin(self.manifest)
        for position, entry in enumerate(self.entries):
            store.append(identifier, position, entry)
        store.finish(identifier)
        return identifier


def run_panel(arms, events, seeds, calibration, settings, metrics, store, llm, *, workers=None,
              calibration_for_event=None):
    def trial(event, seed, name, kind, calls, genome):
        buffer = RolloutBuffer()
        event_calibration = calibration if calibration_for_event is None else calibration_for_event[event.id]
        outcome = rollout(event, event_calibration, settings, buffer, seed=seed, kind=kind, calls=calls,
                          llm=llm, genome=genome, tag=name)
        return buffer, outcome

    jobs = [(event, seed, name, kind, calls, genome)
            for event, seed in product(events, seeds) for name, (kind, calls, genome) in arms.items()]
    rows = {name: [] for name in arms}
    drain_requests = None
    if workers is None:
        workers = llm.batch_size * 3
        drain_requests = llm.drain_requests
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(trial, *job) for job in jobs]
        if drain_requests is not None:
            while not all(future.done() for future in futures):
                drain_requests()
        for (event, seed, name, *_), future in zip(jobs, futures):
            buffer, rollout_result = future.result()
            identifier = buffer.commit(store)
            rows[name].append({
                "platform": event.platform, "event_id": event.id, "seed": seed, "rollout_id": identifier,
                "usage": rollout_result.usage, "routing": rollout_result.routing,
                **score(event, rollout_result, metrics, day=settings.scored_day),
            })
    return {name: {"arm": arms[name], "rows": arm_rows,
                   "usage": usage_total(row["usage"] for row in arm_rows),
                   **{key: mean(row[key] for row in arm_rows)
                      for key in ("fitness", "group_loss", "system_loss", "subtree_jsd", "reply_wasserstein")}}
            for name, arm_rows in rows.items()}


def scheduled(*slots):
    return ("scheduled", len(slots), slots)


def choose_schedules(development, calibration):
    def volume(result):
        return mean(mean(count["log_error"] for count in row["counts"].values())
                    for row in result["rows"])

    choices = ("fitness_grid", "volume_grid")
    return {name: min(development, key=lambda candidate: (
        development[candidate]["fitness"] + weight * volume(development[candidate]),
        calibration[candidate]["fitness"], candidate,
    )) for name, weight in zip(choices, (0.0, VOLUME_WEIGHT))}


def summarize_comparisons(scored, baseline, event_ids):
    def subset(result):
        return {"rows": [row for row in result["rows"] if row["event_id"] in event_ids]}

    output = {}
    for name, result in scored.items():
        contrast = effects(pairs(subset(result), subset(scored[baseline])), ENDPOINT_GUARDS.bootstrap_draws)
        output[name] = {**contrast, "joint": joint_claim(contrast, ENDPOINT_GUARDS)}
    return output


def activation_study(panels, calibration, simulation, metrics, output):
    """Fit activity volume on development and test the zero-call ABM with three slot rules."""
    development_events = (*panels["calibration"], *panels["selection"])

    def panel(store, label, events, slot_count):
        rows = []
        for event in events:
            settings = replace(simulation, slots=slot_count[event.id])
            result = evaluate_arm((event,), ACTIVATION_SEEDS, calibration, settings, metrics,
                                  store, None, kind="abm", calls=0, tag=label)
            rows.extend(result["rows"])
        return {"slots": slot_count, "rows": rows}

    def volume_error(result):
        return mean(mean(count["log_error"] for count in row["counts"].values())
                    for row in result["rows"])

    with TraceStore(output / "trace.sqlite") as store:
        grid = {slots: panel(store, f"development/{slots}", development_events,
                             {event.id: slots for event in development_events})
                for slots in FIXED_SLOT_GRID}
        best = min(grid, key=lambda slots: (volume_error(grid[slots]), slots))
        day_ratio = (sum(len(event.day(2)) for event in development_events)
                     / sum(len(event.day(1)) for event in development_events))
        reference = grid[simulation.slots]["rows"]
        publish_rate = mean(sum(count["simulated"] for count in row["counts"].values())
                            / simulation.slots for row in reference)
        test = panels["test"]
        plans = {
            "fixed_48": {event.id: simulation.slots for event in test},
            "global_fit": {event.id: best for event in test},
            "day_one_scaled": {event.id: min(192, max(24, round(len(event.day(1)) * day_ratio
                                                               / publish_rate)))
                               for event in test},
        }
        frozen = {"fixed_slot_grid": FIXED_SLOT_GRID, "global_slots": best,
                  "day_two_to_one_volume_ratio": day_ratio, "development_publish_rate": publish_rate,
                  "slot_plans": plans, "seeds": ACTIVATION_SEEDS}
        write_json(output / "frozen.json", frozen)
        tested = {name: panel(store, f"test/{name}", test, slots) for name, slots in plans.items()}
        checks = [replay(store, identifier) for identifier, in store.db.execute("SELECT id FROM rollouts")]

    if not all(row["complete"] and row["usage"]["calls"] == 0 for row in checks):
        raise RuntimeError("activation-study trace did not replay as a complete zero-call rollout")
    novel = {event.id for event in test if event.id != REVISIT}
    write_json(output / "report.json", {
        "fit": frozen, "development_volume_error": {slots: volume_error(result)
                                                    for slots, result in grid.items()},
        "test": tested, "new_events": summarize_comparisons(tested, "fixed_48", novel),
        "doomsday": summarize_comparisons(tested, "fixed_48", {REVISIT}),
        "replayed_rollouts": len(checks), "verified_decisions": sum(row["decisions"] for row in checks),
    })


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--csv", type=Path, default=ROOT / "data/deedy_x_replies_labeled_2026-12-31.csv")
    mode = cli.add_mutually_exclusive_group(required=True)
    mode.add_argument("--checkpoint", type=Path)
    mode.add_argument("--activation-only", action="store_true",
                      help="fit ABM slot counts without making any LLM calls")
    cli.add_argument("--output", type=Path, required=True)
    cli.add_argument("--batch-size", type=int, default=8)
    args = cli.parse_args()
    if args.batch_size < 1:
        cli.error("batch size must be positive")
    start = perf_counter()
    args.output.mkdir(parents=True, exist_ok=False)
    dataset, audit = normalize(args.csv, (*PANELS, *NEW_EVENTS))
    write_json(args.output / "dataset.json", dataset)
    events = load_events(args.output / "dataset.json", LOOKBACK_DAYS)
    metrics = MetricSettings(min_authors=3)
    support = SupportSettings(min_replies=4, min_roots=4, min_test_events=5)
    panels = partitions(events, metrics, study=True, support=support)
    for event in events:
        audit["coverage"][event.id].update(event.audit)
        audit["coverage"][event.id]["support"] = observed_support(
            event, metrics.high_activity, metrics.min_authors, support,
        )
    write_json(args.output / "audit.json", audit)

    simulation = SimulationSettings(slots=48)
    calibration = Calibration.fit(panels["calibration"], metrics.high_activity, simulation.max_text)
    if args.activation_only:
        activation_study(panels, calibration, simulation, metrics, args.output)
        return
    baselines = {kind: (kind, 2, None) for kind in ("entropy", "uniform", "fixed")}
    controls = {"abm": ("abm", 0, None), "original": ("evolved", 2, PREVIOUS_GENOME),
                "early": scheduled(0, 1), "late": scheduled(46, 47), "spread": scheduled(12, 36),
                "windowed_rank": ("windowed_rank", 2, PREVIOUS_GENOME)}
    grid = {f"slots_{first:02}_{second:02}": scheduled(first, second)
            for first, second in product((0, 12, 18), (24, 36, 42))}
    budget_four = {"uniform_k4": ("uniform", 4, None), "entropy_k4": ("entropy", 4, None),
                   "rank_k4": ("windowed_rank", 4, PREVIOUS_GENOME)}
    config = {"previous_genome": PREVIOUS_GENOME, "development_seeds": DEVELOPMENT_SEEDS,
              "test_seeds": TEST_SEEDS, "settings": asdict(simulation), "metrics": asdict(metrics),
              "support": asdict(support), "endpoint_guards": asdict(ENDPOINT_GUARDS),
              "grid": grid, "baseline_arms": baselines, "fixed_arms": controls,
              "k4_arms": budget_four, "volume_weight": VOLUME_WEIGHT, "revisited_event": REVISIT}
    write_json(args.output / "config.json", config)
    llm = BatchedQwen(args.checkpoint, args.batch_size)
    config.update(model=asdict(llm.settings), local_prompt_parent_rule=PARENT_RULE.strip(),
                  batch_size=args.batch_size)
    write_json(args.output / "config.json", config)

    with TraceStore(args.output / "trace.sqlite") as store:
        def evaluate(arms, split, seeds):
            result = run_panel(arms, panels[split], seeds, calibration, simulation, metrics, store, llm)
            print(f"{split} complete for {len(result)} arms, {len(llm.cache)} unique prompts.", flush=True)
            return result

        print("Starting live development panel.", flush=True)
        grid_calibration = evaluate(grid, "calibration", DEVELOPMENT_SEEDS)
        development = evaluate({**grid, **baselines, **controls}, "selection", DEVELOPMENT_SEEDS)
        choices = choose_schedules({name: development[name] for name in grid}, grid_calibration)
        baseline = min(baselines, key=lambda name: (development[name]["fitness"], name))
        arms = {**baselines, **controls, **{name: grid[choice] for name, choice in choices.items()},
                **budget_four}
        frozen = {"main_baseline": baseline, "schedule_choices": choices, "arms": arms}
        write_json(args.output / "frozen.json", frozen)
        print(f"Freeze complete. Baseline {baseline}. Schedules {choices}.", flush=True)
        # Run the main budget first so its complete results survive a compute-budget interruption.
        main_test = evaluate({name: arm for name, arm in arms.items() if arm[1] != 4}, "test", TEST_SEEDS)
        write_json(args.output / "main_test.json", main_test)
        extra_test = evaluate(budget_four, "test", TEST_SEEDS)
        all_test = {**main_test, **extra_test}
        replayed = [replay(store, identifier)
                    for identifier, in store.db.execute("SELECT id FROM rollouts")]

    if not all(row["complete"] for row in replayed):
        raise RuntimeError("incomplete replay")
    actual_calls = sum(row["usage"]["calls"] for row in replayed)
    expected_calls = (len(DEVELOPMENT_SEEDS) * (sum(arm[1] for arm in grid.values())
                      + sum(arm[1] for arm in {**grid, **baselines, **controls}.values()))
                      + len(TEST_SEEDS) * len(panels["test"]) * sum(arm[1] for arm in arms.values()))
    if actual_calls != expected_calls:
        raise RuntimeError(f"expected {expected_calls} allocations, found {actual_calls}")
    novel = {event.id for event in panels["test"] if event.id != REVISIT}
    verification = {"replayed_rollouts": len(replayed), "decisions": sum(r["decisions"] for r in replayed),
                    "allocated_calls": actual_calls,
                    "fallbacks": sum(r["usage"]["failures"] for r in replayed),
                    "unique_generations": len(llm.cache), "batches": llm.batch_count,
                    "generation_seconds": llm.generation_seconds, "wall_seconds": perf_counter() - start}
    write_json(args.output / "report.json", {
        "configuration": config, "frozen": frozen, "verification": verification,
        "grid_calibration": grid_calibration, "development": development, "test": all_test,
        "new_events_vs_baseline": summarize_comparisons(main_test, baseline, novel),
        "doomsday_vs_baseline": summarize_comparisons(main_test, baseline, {REVISIT}),
        "new_events_vs_original": summarize_comparisons(main_test, "original", novel),
        "k4_vs_entropy": summarize_comparisons(extra_test, "entropy_k4", novel),
    })
    print(verification, flush=True)


if __name__ == "__main__":
    main()
