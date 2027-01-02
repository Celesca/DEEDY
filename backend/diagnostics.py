"""Trace eligibility, routing behavior, and pilot repeatability diagnostics."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from statistics import mean, stdev

from .data import COHORTS, DAY


@dataclass(frozen=True)
class SupportSettings:
    min_replies: int = 0
    min_roots: int = 0
    min_cohorts: int = 1
    min_test_events: int = 1

    def __post_init__(self):
        if min(self.min_replies, self.min_roots) < 0:
            raise ValueError("minimum reply and root counts must be nonnegative")
        if not 1 <= self.min_cohorts <= len(COHORTS) or self.min_test_events < 1:
            raise ValueError("invalid minimum cohort or test event count")


def observed_support(event, high_activity, min_authors, limits):
    day_one, day_two = event.day(1), event.day(2)
    authors = {group: set() for group in COHORTS}
    roots = 0
    for message in day_two:
        authors[event.cohort(message.actor, high_activity)].add(message.actor)
        roots += message.parent == message.seed_id

    author_counts = {group: len(keys) for group, keys in authors.items()}
    eligible_cohorts = [group for group, count in author_counts.items() if count >= min_authors]
    replies = len(day_two) - roots
    checks = {
        "launch_seeds": len(event.seeds) > 0,
        "both_event_days": bool(day_one and day_two),
        "day_2_replies": replies >= limits.min_replies,
        "day_2_roots": roots >= limits.min_roots,
        "eligible_cohorts": len(eligible_cohorts) >= limits.min_cohorts,
    }
    return {
        "launch_seeds": len(event.seeds), "messages_by_day": [len(day_one), len(day_two)],
        "day_2_replies": replies, "day_2_roots": roots, "day_2_authors_by_cohort": author_counts,
        "eligible_cohorts": eligible_cohorts, "eligible": all(checks.values()),
        "failed_checks": [key for key, passed in checks.items() if not passed],
    }


def routing_diagnostics(entries, *, anchor, slots, seed_count, scored_day=2):
    offers_by_cohort = dict.fromkeys(COHORTS, 0)
    calls_by_cohort = dict.fromkeys(COHORTS, 0)
    offers_by_hour, calls_by_hour = [0] * 24, [0] * 24
    call_slots = []
    reply_opportunities = forced_calls = 0
    for row in entries:
        if row["day"] != scored_day:
            continue
        hour = (row["at"] - anchor - (scored_day - 1) * DAY) // 3600
        cohort = row["cohort"]
        offers_by_cohort[cohort] += 1
        offers_by_hour[hour] += 1
        reply_opportunities += len(row["visible_ids"]) > seed_count
        if row["route"] == "llm":
            position = row["position"] % slots
            call_slots.append(position)
            calls_by_cohort[cohort] += 1
            calls_by_hour[hour] += 1
            forced_calls += row["calls_left_before"] == slots - position
    return {
        f"day_{scored_day}_slots_with_reply_target": reply_opportunities,
        "forced_calls": forced_calls, "call_slots": call_slots,
        "offers_by_cohort": offers_by_cohort, "calls_by_cohort": calls_by_cohort,
        "offers_by_hour": offers_by_hour, "calls_by_hour": calls_by_hour,
    }


def routing_totals(rows, *, scored_day=2):
    totals = {}
    for key in (f"day_{scored_day}_slots_with_reply_target", "forced_calls"):
        totals[key] = sum(row[key] for row in rows)
    for key in ("calls_by_cohort", "offers_by_cohort"):
        totals[key] = {group: sum(row[key][group] for row in rows) for group in COHORTS}
    for key in ("calls_by_hour", "offers_by_hour"):
        totals[key] = [sum(row[key][hour] for row in rows) for hour in range(24)]
    total_calls = sum(totals["calls_by_hour"])
    totals["forced_call_share"] = totals["forced_calls"] / total_calls if total_calls else None
    return totals


def allocation_diversity(evaluations):
    signatures = {}
    for evaluation in evaluations:
        genome = tuple(evaluation["genome"])
        signatures.setdefault(genome, set()).add(allocation_signature(evaluation))
    patterns = set().union(*signatures.values())
    stable = [next(iter(choices)) for choices in signatures.values() if len(choices) == 1]
    shared = Counter(stable)
    return {
        "distinct_genomes": len(signatures), "distinct_call_patterns": len(patterns),
        "genomes_with_multiple_patterns": len(signatures) - len(stable),
        "stable_genomes_sharing_a_pattern": sum(count for count in shared.values() if count > 1),
    }


def allocation_signature(evaluation):
    return tuple(sorted((row["platform"], row["event_id"], row["seed"],
                         tuple(row["routing"]["call_slots"])) for row in evaluation["rows"]))


def repeatability(evaluations):
    grouped = defaultdict(lambda: defaultdict(lambda: defaultdict(list)))
    for panel in evaluations:
        key = panel["candidate"], panel["calls_per_rollout"]
        for row in panel["rows"]:
            grouped[key][row["platform"], row["event_id"]][row["seed"]].append(row)

    result = []
    for (candidate, budget), traces in grouped.items():
        summaries = []
        for (platform, event_id), by_seed in traces.items():
            metrics = {}
            for metric in ("fitness", "group_loss", "system_loss"):
                values = [[row[metric] for row in repeats] for repeats in by_seed.values()]
                mean_scores = [mean(repeats) for repeats in values]
                metrics[metric] = {
                    "mean": mean(mean_scores),
                    "within_seed_sd": {
                        seed: stdev(repeats) if len(repeats) > 1 else None
                        for seed, repeats in zip(by_seed, values)
                    },
                    "between_seed_means_sd": stdev(mean_scores) if len(mean_scores) > 1 else None,
                }
            summaries.append({"platform": platform, "event_id": event_id, "scores": metrics})
        result.append({"candidate": candidate, "calls_per_rollout": budget, "traces": summaries})
    return result
