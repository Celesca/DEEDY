"""Pilot and confirmatory experiment orchestration."""

from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from math import ceil, isfinite
from statistics import mean

from .diagnostics import SupportSettings, allocation_diversity, observed_support, routing_totals
from .metrics import paired_bootstrap, platform_mean, score
from .search import OPTIMIZERS, search, summarize_search
from .simulation import rollout, summarize_usage


BASELINES = ("uniform", "fixed", "entropy")
ENDPOINTS = ("group_loss", "system_loss", "subtree_jsd", "reply_wasserstein",
             "comment_log_error", "reply_log_error")


@dataclass(frozen=True)
class StudySettings:
    calls: int
    evaluations: int
    rollout_seeds: tuple[int, ...]
    search_seeds: tuple[int, ...]
    delay_seconds: int = 3600
    bootstrap_draws: int = 2000
    minimum_group_gain: float = 0.02
    minimum_system_gain: float = 0.02
    macro_tolerance: float = 0.02
    volume_tolerance: float = 0.10
    target: float | None = None

    def __post_init__(self):
        if self.calls < 0 or self.evaluations < 5 or self.delay_seconds <= 0 or self.bootstrap_draws < 1:
            raise ValueError("invalid budget, evaluation count, delay, or bootstrap draw count")
        for seeds in (self.rollout_seeds, self.search_seeds):
            if not seeds or len(set(seeds)) != len(seeds):
                raise ValueError("seed panels must be nonempty and contain distinct seeds")
        limits = [self.minimum_group_gain, self.minimum_system_gain, self.macro_tolerance,
                  self.volume_tolerance]
        if self.target is not None:
            limits.append(self.target)
        if any(not isfinite(value) or value < 0 for value in limits):
            raise ValueError("target, margins and tolerances must be finite and nonnegative")


def partitions(events, metrics, *, study, support=SupportSettings()):
    panels = {split: tuple(event for event in events if event.split == split)
              for split in ("calibration", "selection", "test")}
    required = tuple(panels) if study else ("calibration", "selection")
    if any(not panels[split] for split in required):
        raise ValueError(f"required trace splits: {', '.join(required)}")
    calibrated = {event.platform for event in panels["calibration"]}
    if study and any({event.platform for event in panels[split]} != calibrated for split in required):
        raise ValueError("each study split must cover the same platforms")
    if study:
        test_events = len({event.id for event in panels["test"]})
        if test_events < support.min_test_events:
            raise ValueError(f"holdout has {test_events} independent events; minimum is {support.min_test_events}")
    excluded = []
    for split in required:
        for event in panels[split]:
            if event.platform not in calibrated:
                raise ValueError(f"{event.key}: platform absent from calibration")
            coverage = observed_support(event, metrics.high_activity, metrics.min_authors, support)
            if not coverage["eligible"]:
                excluded.append(f"{event.key} ({', '.join(coverage['failed_checks'])})")
    if excluded:
        raise ValueError(f"traces fail the configured support rules: {', '.join(excluded)}")
    return panels


def usage_total(rows):
    totals = Counter()
    reasons = Counter()
    for row in rows:
        totals.update({key: value for key, value in row.items() if key != "fallback_reasons"})
        reasons.update(row["fallback_reasons"])
    return {**summarize_usage(()), **totals, "fallback_reasons": dict(reasons)}


def evaluate(events, seeds, calibration, settings, metrics, store, llm, *, kind, calls,
             genome=None, condition="zero_shot", delay=0, tag=None):
    rows = []
    for event in events:
        for seed in seeds:
            result = rollout(event, calibration, settings, store, seed=seed, kind=kind,
                             calls=calls, llm=llm, genome=genome, condition=condition, delay=delay, tag=tag)
            rows.append({"event_id": event.id, "platform": event.platform, "seed": seed,
                         "rollout_id": result.id, "usage": result.usage, "routing": result.routing,
                         **score(event, result, metrics, day=settings.scored_day)})
    return {
        "kind": kind, "condition": condition, "delay_seconds": delay, "calls_per_rollout": calls,
        "group_loss": platform_mean((row["platform"], row["group_loss"]) for row in rows),
        "system_loss": platform_mean((row["platform"], row["system_loss"]) for row in rows),
        "fitness": platform_mean((row["platform"], row["fitness"]) for row in rows),
        "routing": routing_totals([row["routing"] for row in rows], scored_day=settings.scored_day),
        "usage": usage_total(row["usage"] for row in rows), "rows": rows,
    }


def planned_study_calls(panels, settings, sweep):
    c, s, t = (len(panels[split]) for split in ("calibration", "selection", "test"))
    searches = (len(OPTIMIZERS) + 2) * len(settings.search_seeds)
    checkpoints = len({ceil(settings.evaluations * index / 4) for index in range(1, 5)})
    evaluation_calls = searches * (settings.evaluations * c + checkpoints * s) * settings.calls
    baseline_calls = len(BASELINES) * s * settings.calls
    # Eight regular arms, four conditioned arms, and two delayed arms. ABM costs zero calls.
    holdout_calls = 14 * t * settings.calls
    sweep_calls = (len(BASELINES) + 1) * s * sum(sweep)
    return len(settings.rollout_seeds) * (evaluation_calls + baseline_calls + holdout_calls + sweep_calls)


def endpoint(row, metric):
    if metric.endswith("_log_error"):
        return row["counts"][metric.split("_", 1)[0]]["log_error"]
    return row[metric]


def pairs(evolved, comparator):
    reference = {(row["platform"], row["event_id"], row["seed"]): row for row in comparator["rows"]}
    rows = []
    for row in evolved["rows"]:
        key = row["platform"], row["event_id"], row["seed"]
        if key not in reference:
            raise ValueError("evaluation panels must match for paired comparisons")
        control = reference.pop(key)
        rows.append((key, {metric: endpoint(control, metric) - endpoint(row, metric)
                           for metric in ENDPOINTS}))
    if reference:
        raise ValueError("evaluation panels must match for paired comparisons")
    return rows


def differences_in_gain(after, before):
    base = dict(before)
    return [(key, {metric: value - base[key][metric] for metric, value in gains.items()})
            for key, gains in after]


def effects(rows, draws):
    by_event = defaultdict(lambda: defaultdict(list))
    for (platform, event_id, _seed), values in rows:
        for metric, value in values.items():
            by_event[platform, event_id][metric].append(value)
    per_event = [{"platform": platform, "event_id": event_id,
                  **{metric: mean(values) for metric, values in metrics.items()}}
                 for (platform, event_id), metrics in by_event.items()]
    platforms = sorted({row["platform"] for row in per_event})

    def uncertainty(panel):
        return {metric: paired_bootstrap(
            [(row["platform"], row["event_id"], row[metric]) for row in panel], draws, 1834
        ) for metric in ENDPOINTS}

    return {"per_event": per_event, "pooled": uncertainty(per_event),
            "by_platform": {platform: uncertainty([row for row in per_event if row["platform"] == platform])
                            for platform in platforms}}


def joint_claim(effect, settings):
    pooled = effect["pooled"]
    components = {
        "group": pooled["group_loss"]["ci95"] is not None
        and pooled["group_loss"]["ci95"][0] >= settings.minimum_group_gain,
        "system": pooled["system_loss"]["ci95"] is not None
        and pooled["system_loss"]["ci95"][0] >= settings.minimum_system_gain,
        "macro_components": all(pooled[metric]["mean"] >= -settings.macro_tolerance
                                for metric in ("subtree_jsd", "reply_wasserstein")),
        "volume": all(pooled[metric]["mean"] >= -settings.volume_tolerance
                      for metric in ("comment_log_error", "reply_log_error")),
    }
    return {"meets_criteria": all(components.values()), "checks": components}


def cost_overlap(sweep):
    curves = defaultdict(list)
    for panel in sweep:
        if panel["usage"]["unreported_cost_calls"] == 0:
            curves[panel["kind"]].append(panel)
    comparisons = {}
    for baseline in BASELINES:
        points = []
        for evolved in curves["evolved"]:
            for control in curves[baseline]:
                a = evolved["usage"]["known_cost"] / len(evolved["rows"])
                b = control["usage"]["known_cost"] / len(control["rows"])
                if abs(a - b) <= 0.20 * max(a, b):
                    points.append({"evolved_calls": evolved["calls_per_rollout"],
                                   "baseline_calls": control["calls_per_rollout"],
                                   "evolved_cost_per_rollout": a, "baseline_cost_per_rollout": b,
                                   "group_gain": control["group_loss"] - evolved["group_loss"],
                                   "system_gain": control["system_loss"] - evolved["system_loss"]})
        comparisons[baseline] = points
    return comparisons


def run_study(panels, calibration, sim, metrics, settings, store, llm, sweep, save_frozen):
    seeds, calls = settings.rollout_seeds, settings.calls
    calibration_panel, selection_panel, test_panel = (panels[key] for key in ("calibration", "selection", "test"))

    def panel(events, kind, budget=calls, genome=None, **kwargs):
        return evaluate(events, seeds, calibration, sim, metrics, store, llm,
                        kind=kind, calls=budget, genome=genome, **kwargs)

    runs = []
    for method, mode in [*((method, "evolved") for method in OPTIMIZERS),
                         ("ga", "group_only"), ("ga", "context_only")]:
        for seed in settings.search_seeds:
            def candidate(genome, number):
                return panel(calibration_panel, mode, genome=genome,
                             tag=f"{method}/{mode}/{seed}/evaluation/{number}")

            def selection(genome, number):
                return panel(selection_panel, mode, genome=genome,
                             tag=f"{method}/{mode}/{seed}/selection/{number}")

            result = search(method, mode, seed, settings.evaluations, candidate, selection,
                            settings.target if mode == "evolved" else None)
            result["allocation_diversity"] = allocation_diversity(result["evaluations"])
            runs.append(result)

    selected = {}
    for name, method, mode in (("evolved", "ga", "evolved"), ("random_search", "random", "evolved"),
                               ("local_search", "local", "evolved"), ("group_only", "ga", "group_only"),
                               ("context_only", "ga", "context_only")):
        finalists = [run for run in runs if run["mode"] == mode and run["optimizer"] == method]
        winner = min(finalists, key=lambda run: (run["chosen"]["fitness"], run["seed"]))
        candidate = winner["chosen"]
        selected[name] = {"optimizer": method, "kind": mode, "search_seed": winner["seed"],
                          "checkpoint": candidate["checkpoint"], "genome": candidate["genome"],
                          "selection_fitness": candidate["fitness"]}
    baselines = {kind: panel(selection_panel, kind, tag="baseline_selection") for kind in BASELINES}
    strongest = min(baselines, key=lambda kind: (baselines[kind]["fitness"], kind))
    sweep_results = []
    for budget in sweep:
        for kind in ("evolved", *BASELINES):
            genome = selected["evolved"]["genome"] if kind == "evolved" else None
            sweep_results.append(panel(selection_panel, kind, budget, genome, tag="budget_sweep"))

    frozen = {"selected": selected, "primary_baseline": strongest, "settings": asdict(settings)}
    save_frozen(frozen)
    zero = {name: panel(test_panel, row["kind"], genome=row["genome"], tag=f"holdout/{name}")
            for name, row in selected.items()}
    zero.update({kind: panel(test_panel, kind, tag="holdout") for kind in BASELINES})
    zero["abm"] = panel(test_panel, "abm", 0, tag="holdout")
    conditioned = {kind: panel(test_panel, kind, genome=selected.get(kind, {}).get("genome"),
                               condition="one_day", tag="holdout")
                   for kind in ("evolved", *BASELINES)}
    delayed = {kind: panel(test_panel, kind, genome=selected.get(kind, {}).get("genome"),
                          delay=settings.delay_seconds, tag="holdout")
               for kind in ("evolved", "uniform")}

    draws = settings.bootstrap_draws
    normal_gains = {name: pairs(zero["evolved"], result) for name, result in zero.items() if name != "evolved"}
    comparisons = {name: effects(rows, draws) for name, rows in normal_gains.items()}
    conditioning = {kind: effects(differences_in_gain(pairs(conditioned["evolved"], conditioned[kind]),
                                                      normal_gains[kind]), draws) for kind in BASELINES}
    feedback = effects(differences_in_gain(pairs(delayed["evolved"], delayed["uniform"]),
                                          normal_gains["uniform"]), draws)

    discovery = usage_total(
        panel_result["usage"] for run in runs for phase in ("evaluations", "selection")
        for panel_result in run[phase]
    )
    return {
        "frozen": frozen, "search_runs": runs, "search_summary": summarize_search(runs, settings.target),
        "selection_baselines": baselines, "budget_sweep": sweep_results,
        "selection_spend_overlap": cost_overlap(sweep_results),
        "holdout": {"zero_shot": zero, "one_day": conditioned, "delayed": delayed},
        "effects": comparisons, "conditioning_gain_difference": conditioning,
        "delayed_gain_difference": feedback, "joint_claim": joint_claim(comparisons[strongest], settings),
        "costs": {
            "search_and_finalist_selection": discovery,
            "baseline_selection": usage_total(result["usage"] for result in baselines.values()),
            "budget_sweep": usage_total(result["usage"] for result in sweep_results),
            "holdout": usage_total(result["usage"] for stage in (zero, conditioned, delayed)
                                   for result in stage.values()),
        },
    }
