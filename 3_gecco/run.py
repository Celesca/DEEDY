#!/usr/bin/env python3
"""Run the GECCO simulation and research protocol from a local trace export."""

import argparse
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.data import load_events
from backend.diagnostics import SupportSettings, observed_support, repeatability
from backend.experiment import StudySettings, evaluate, partitions, planned_study_calls, run_study
from backend.metrics import MetricSettings, audit_coded_sample, blinded_sample
from backend.openrouter import ModelSettings, OpenRouter
from backend.policies import GENE_MAX, GENE_MIN, GENES, Calibration
from backend.simulation import SimulationSettings, replay
from backend.trace import TraceStore


def csv_ints(value):
    try:
        values = tuple(int(part.strip()) for part in value.split(","))
    except ValueError as exc:
        raise argparse.ArgumentTypeError("expected comma-separated integers") from exc
    if len(set(values)) != len(values):
        raise argparse.ArgumentTypeError("values must be distinct")
    return values


def add_support_arguments(command):
    command.add_argument("--high-activity", type=int, default=3)
    command.add_argument("--min-authors", type=int, default=1)
    command.add_argument("--min-replies", type=int, default=0, help="minimum observed day-2 replies per trace")
    command.add_argument("--min-roots", type=int, default=0, help="minimum observed day-2 top-level comments per trace")
    command.add_argument("--min-cohorts", type=int, default=1, help="minimum day-2 cohorts meeting --min-authors")


def parser():
    main = argparse.ArgumentParser(description=__doc__)
    commands = main.add_subparsers(dest="command", required=True)
    audit = commands.add_parser("audit", help="normalize the trace and report coverage")
    audit.add_argument("dataset", type=Path)
    audit.add_argument("--lookback-days", type=int, default=30)
    add_support_arguments(audit)
    read = commands.add_parser("replay", help="verify a rollout and reconstruct its timeline")
    read.add_argument("database", type=Path)
    read.add_argument("rollout_id")
    labels = commands.add_parser("coding-audit", help="score agreement on a blinded double-coded JSON sample")
    labels.add_argument("labels", type=Path)
    labels.add_argument("--provenance", type=Path, help="separate sample metadata for stratified agreement")
    sample = commands.add_parser("coding-sample", help="draw a blinded day-2 sample for human coding")
    sample.add_argument("dataset", type=Path)
    sample.add_argument("database", type=Path)
    sample.add_argument("rollout_ids", nargs="+")
    sample.add_argument("--size", type=int, required=True)
    sample.add_argument("--seed", type=int, default=17)
    sample.add_argument("--lookback-days", type=int, default=30)
    sample.add_argument("--high-activity", type=int, default=3)
    sample.add_argument("--balance-sources", action="store_true", help="sample equally from observed, ABM, and LLM")
    sample.add_argument("--provenance", type=Path, help="write a separate file to keep from coders")

    defaults = ModelSettings()
    for name, title in (("pilot", "evaluate ABM and uniform budgets on selection events"),
                        ("study", "search, freeze, then score the holdout protocol")):
        command = commands.add_parser(name, help=title)
        command.add_argument("dataset", type=Path)
        command.add_argument("--output", type=Path, required=True, help="new output directory")
        command.add_argument("--lookback-days", type=int, default=30)
        command.add_argument("--slots", type=int, default=24, help="fixed slots per day per rollout")
        command.add_argument("--feed-size", type=int, default=6)
        command.add_argument("--directed-size", type=int, default=3)
        command.add_argument("--rollout-seeds", type=csv_ints, default=(17,))
        add_support_arguments(command)
        command.add_argument("--size-bins", type=csv_ints, default=(1, 3, 7))
        command.add_argument("--depth-bins", type=csv_ints, default=(0, 1, 3))
        command.add_argument("--rare-share", type=float, default=0.10)
        command.add_argument("--model", default=defaults.model)
        command.add_argument("--provider", default=defaults.provider)
        command.add_argument("--input-tokens", type=int, default=defaults.max_input_tokens)
        command.add_argument("--output-tokens", type=int, default=defaults.max_output_tokens)
        command.add_argument("--prompt-price", type=float, default=defaults.prompt_price_per_million,
                             help="provider price cap per million prompt tokens")
        command.add_argument("--completion-price", type=float, default=defaults.completion_price_per_million,
                             help="provider price cap per million completion tokens")
        command.add_argument("--timeout", type=float, default=defaults.timeout_seconds)
        command.add_argument("--plan", action="store_true", help="print planned calls and estimated cost only")
    pilot = commands.choices["pilot"]
    pilot.add_argument("--budgets", type=csv_ints, default=(0,), help="comma-separated pilot call budgets")
    pilot.add_argument("--one-trace", action="store_true", help="use only the first selection trace")
    pilot.add_argument("--repeats", type=int, default=1, help="re-evaluate each policy on each fixed rollout seed")
    pilot.add_argument("--genomes", type=Path, help="JSON object of named, fixed router genomes to probe")
    study = commands.choices["study"]
    study.add_argument("--calls", type=int, required=True, help="fixed day-2 calls per rollout")
    study.add_argument("--evaluations", type=int, default=8, help="candidates per optimizer and search seed")
    study.add_argument("--search-seeds", type=csv_ints, default=(41, 97))
    study.add_argument("--min-test-events", type=int, default=1, help="minimum independent holdout event IDs")
    study.add_argument("--sweep", type=csv_ints, default=(), help="optional selection-only budget sweep")
    study.add_argument("--delay-seconds", type=int, default=3600)
    study.add_argument("--bootstrap-draws", type=int, default=2000)
    study.add_argument("--minimum-group-gain", type=float, default=0.02)
    study.add_argument("--minimum-system-gain", type=float, default=0.02)
    study.add_argument("--macro-tolerance", type=float, default=0.02)
    study.add_argument("--volume-tolerance", type=float, default=0.10)
    study.add_argument("--target", type=float, help="fitness target prespecified from development")
    return main


def report_json(value):
    return json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False)


def write_json(path, value):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(report_json(value) + "\n", encoding="utf-8")
    temporary.replace(path)


def support_settings(args):
    return SupportSettings(args.min_replies, args.min_roots, args.min_cohorts,
                           getattr(args, "min_test_events", 1))


def read_genomes(path):
    if path is None:
        return {}
    genomes = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(genomes, dict) or not genomes:
        raise ValueError("genomes must be a nonempty JSON object of named arrays")
    for name, genome in genomes.items():
        if (not name.strip() or name in ("abm", "uniform") or not isinstance(genome, list)
                or len(genome) != len(GENES) or any(
                    type(value) not in (int, float) or not GENE_MIN <= value <= GENE_MAX
                    for value in genome
                )):
            raise ValueError(f"pilot genome {name!r} needs {len(GENES)} values in [{GENE_MIN:g}, {GENE_MAX:g}] "
                             "and a name other than abm or uniform")
    return genomes


def run_experiment(args, events):
    sim = SimulationSettings(args.slots, args.feed_size, args.directed_size)
    metrics = MetricSettings(args.high_activity, args.min_authors, args.size_bins,
                             args.depth_bins, args.rare_share)
    models = ModelSettings(args.model, args.provider, args.input_tokens, args.output_tokens,
                           args.prompt_price, args.completion_price, args.timeout)
    is_study = args.command == "study"
    support = support_settings(args)
    split = partitions(events, metrics, study=is_study, support=support)
    settings = None
    pilots = []
    if is_study:
        settings = StudySettings(
            args.calls, args.evaluations, args.rollout_seeds, args.search_seeds, args.delay_seconds,
            args.bootstrap_draws, args.minimum_group_gain, args.minimum_system_gain,
            args.macro_tolerance, args.volume_tolerance, args.target,
        )
        budgets = (args.calls, *args.sweep)
        planned = planned_study_calls(split, settings, args.sweep)
    else:
        budgets = args.budgets
        if args.repeats < 1:
            raise ValueError("pilot repeats must be positive")
        genomes = read_genomes(args.genomes)
        if genomes and not any(budgets):
            raise ValueError("probing router genomes requires a positive budget")
        if args.one_trace:
            split["selection"] = split["selection"][:1]
        for budget in budgets:
            pilots.append(("uniform" if budget else "abm", None, budget))
            if budget:
                pilots.extend((name, genome, budget) for name, genome in genomes.items())
        planned = sum(budget for _, _, budget in pilots) * len(split["selection"]) * len(args.rollout_seeds)
        planned *= args.repeats
    if any(not 0 <= value <= sim.slots for value in budgets):
        raise ValueError("call budgets must be within the number of slots")

    plan = {"decision_calls": planned, "estimated_cost_at_configured_caps": planned * models.estimate_per_call,
            "model": asdict(models) if planned else None}
    if args.plan:
        print(report_json(plan))
        return 0
    calibration = Calibration.fit(split["calibration"], metrics.high_activity, sim.max_text)
    llm = OpenRouter(models, ROOT / ".env") if planned else None
    args.output.mkdir(parents=True, exist_ok=False)
    input_metadata = {
        "dataset_sha256": hashlib.sha256(args.dataset.read_bytes()).hexdigest(),
        "lookback_days": args.lookback_days, "rollout_seeds": args.rollout_seeds,
        "simulation": asdict(sim), "metrics": asdict(metrics), "genome_fields": GENES, "plan": plan,
        "support_settings": asdict(support),
        "panels": {key: [event.key for event in panel] for key, panel in split.items()},
        "audit": {event.key: event.audit for event in events},
        "trace_support": {
            event.key: observed_support(event, metrics.high_activity, metrics.min_authors, support)
            for event in events
        },
    }
    if not is_study:
        input_metadata["pilot_settings"] = {"budgets": args.budgets, "repeats": args.repeats, "genomes": genomes}
    write_json(args.output / "config.json", input_metadata)
    with TraceStore(args.output / "trace.sqlite") as store:
        if is_study:
            def save_frozen(frozen):
                write_json(args.output / "frozen.json", frozen)

            report = run_study(split, calibration, sim, metrics, settings, store, llm, args.sweep, save_frozen)
            usage = list(report["costs"].values())
        else:
            results = []
            for name, genome, budget in pilots:
                for repeat in range(1, args.repeats + 1):
                    result = evaluate(
                        split["selection"], args.rollout_seeds, calibration, sim, metrics, store, llm,
                        kind=name if genome is None else "evolved", genome=genome, calls=budget,
                        tag=f"pilot/{name}/{budget}/{repeat}",
                    )
                    results.append({"candidate": name, "repeat": repeat, **result})
            report = {"pilot": results, "repeatability": repeatability(results)}
            usage = [result["usage"] for result in results]
    attempted = sum(result["calls"] for result in usage)
    if attempted != planned:
        raise RuntimeError(f"planned {planned} calls, ledger records {attempted}")
    failures = sum(result["failures"] for result in usage)
    write_json(args.output / "report.json", {"configuration": input_metadata, **report})
    print(report_json({
        "report": str(args.output / "report.json"), "trace": str(args.output / "trace.sqlite"),
        "calls": attempted, "fallbacks": failures,
        "known_cost": sum(result["known_cost"] for result in usage),
        "unreported_cost_calls": sum(result["unreported_cost_calls"] for result in usage),
    }))
    return int(bool(attempted) and failures == attempted)


def main():
    command = parser()
    args = command.parse_args()
    try:
        if args.command == "replay":
            if not args.database.is_file():
                raise ValueError(f"trace database does not exist: {args.database}")
            with TraceStore(args.database, readonly=True) as store:
                print(report_json(replay(store, args.rollout_id)))
        elif args.command == "coding-audit":
            items = json.loads(args.labels.read_text(encoding="utf-8"))
            provenance = json.loads(args.provenance.read_text(encoding="utf-8")) if args.provenance else None
            print(report_json(audit_coded_sample(items, provenance)))
        elif args.command == "coding-sample":
            if not args.database.is_file():
                raise ValueError(f"trace database does not exist: {args.database}")
            events = load_events(args.dataset, args.lookback_days)
            with TraceStore(args.database, readonly=True) as store:
                rollouts = [replay(store, identifier, include_message_provenance=True)
                            for identifier in dict.fromkeys(args.rollout_ids)]
            items, provenance = blinded_sample(events, rollouts, args.size, args.seed,
                                               high_activity=args.high_activity,
                                               balance_sources=args.balance_sources)
            if args.provenance:
                with args.provenance.open("x", encoding="utf-8") as handle:
                    handle.write(report_json(provenance) + "\n")
            print(report_json(items))
        else:
            events = load_events(args.dataset, args.lookback_days)
            if args.command == "audit":
                metrics = MetricSettings(high_activity=args.high_activity, min_authors=args.min_authors)
                support = support_settings(args)
                print(report_json([
                    {"event_id": event.id, "platform": event.platform, "split": event.split,
                     "has_both_days": bool(event.day(1) and event.day(2)), **event.audit,
                     "support": observed_support(event, metrics.high_activity, metrics.min_authors, support)}
                    for event in events
                ]))
            else:
                return run_experiment(args, events)
    except (KeyError, TypeError, ValueError, OSError) as exc:
        command.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
