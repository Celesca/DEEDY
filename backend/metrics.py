"""Frozen pilot reaction codebook and the paper's co-primary endpoints."""

from bisect import bisect_left
from collections import Counter, defaultdict
from dataclasses import dataclass
import hashlib
import json
from math import log1p, log2
from random import Random
import re
from statistics import mean


from .data import COHORTS, DAY, REACTIONS, Message


QUESTION = re.compile(r"^\s*(?:how|what|when|where|why|who|could|does|is there)\b", re.I)
OPPOSE = re.compile(r"\b(?:oppose|disagree|against|bad|wrong|unfair|reject|terrible|hate|not good)\b", re.I)
SUPPORT = re.compile(r"\b(?:support|agree|great|good|helpful|excellent|approve|love|glad)\b", re.I)


@dataclass(frozen=True)
class MetricSettings:
    high_activity: int = 3
    min_authors: int = 1
    size_bins: tuple[int, ...] = (1, 3, 7)
    depth_bins: tuple[int, ...] = (0, 1, 3)
    rare_share: float = 0.10

    def __post_init__(self):
        if self.high_activity < 2 or self.min_authors < 1 or not 0 < self.rare_share <= 1:
            raise ValueError("invalid activity threshold, author minimum, or rare-label share")
        for bounds, minimum in ((self.size_bins, 1), (self.depth_bins, 0)):
            if not bounds or min(bounds) < minimum or tuple(sorted(set(bounds))) != tuple(bounds):
                raise ValueError("bins must be strictly increasing valid integer upper bounds")


def reaction(text):
    """Pilot codebook: questions first, then opposition, support, and other."""
    if "?" in text or QUESTION.match(text):
        return "question"
    if OPPOSE.search(text):
        return "opposition"
    if SUPPORT.search(text):
        return "support"
    return "other"


def authors_by_cohort(messages, cohort_of):
    authors = {group: defaultdict(Counter) for group in COHORTS}
    for message in messages:
        kind = "comment" if message.parent == message.seed_id else "reply"
        authors[cohort_of(message.actor)][message.actor][kind, reaction(message.text)] += 1
    return authors


def author_distribution(authors):
    weights = Counter()
    for contributions in authors.values():
        total = sum(contributions.values()) * len(authors)
        for key, count in contributions.items():
            weights[key] += count / total
    return weights


def probability(counts):
    total = sum(counts.values())
    return {key: count / total for key, count in counts.items()} if total else {}


def jsd(left, right):
    if not left or not right:
        return float(bool(left) != bool(right))
    result = 0.0
    for key in sorted(left.keys() | right.keys()):
        p, q = left.get(key, 0), right.get(key, 0)
        if p:
            result += p * log2(2 * p / (p + q)) / 2
        if q:
            result += q * log2(2 * q / (p + q)) / 2
    return min(1.0, max(0.0, result))


def subtrees(messages, settings):
    roots, reachable = {}, {}
    for message in messages:
        if message.parent == message.seed_id:
            reachable[message.id] = (message.id, 0)
            roots[message.id] = (1, 0)
        elif message.parent in reachable:
            root, parent_depth = reachable[message.parent]
            depth = parent_depth + 1
            reachable[message.id] = (root, depth)
            size, max_depth = roots[root]
            roots[root] = (size + 1, max(max_depth, depth))
    return Counter((bisect_left(settings.size_bins, size), bisect_left(settings.depth_bins, depth))
                   for size, depth in roots.values())


def hourly_replies(messages, start):
    return Counter((message.at - start) // 3600 for message in messages
                   if message.parent != message.seed_id)


def reply_wasserstein(left, right):
    if not left or not right:
        return float(bool(left) != bool(right))
    left, right = probability(left), probability(right)
    cumulative = 0.0
    distance = 0.0
    for hour in range(23):
        cumulative += left.get(hour, 0) - right.get(hour, 0)
        distance += abs(cumulative)
    return min(1.0, distance / 23)


def score(event, rollout, settings, *, day=2):
    observed = event.day(day)
    start = event.anchor + (day - 1) * DAY
    simulated = tuple(row for row in rollout.public if start <= row.at < start + DAY)
    actual_authors = authors_by_cohort(observed, lambda actor: event.cohort(actor, settings.high_activity))
    simulated_authors = authors_by_cohort(simulated, rollout.cohorts.__getitem__)
    cohorts = {}
    for group in COHORTS:
        actual = author_distribution(actual_authors[group])
        model = author_distribution(simulated_authors[group])
        eligible = len(actual_authors[group]) >= settings.min_authors
        cohorts[group] = {
            "observed_authors": len(actual_authors[group]),
            "simulated_authors": len(simulated_authors[group]),
            "observed_messages": sum(sum(counts.values()) for counts in actual_authors[group].values()),
            "simulated_messages": sum(sum(counts.values()) for counts in simulated_authors[group].values()),
            "eligible": eligible,
            "jsd": jsd(actual, model) if eligible else None,
            "distribution": {
                f"{kind}/{label}": {"observed": actual.get((kind, label), 0.0),
                                    "simulated": model.get((kind, label), 0.0)}
                for kind in ("comment", "reply") for label in REACTIONS
            },
            "rare_label_error": {
                label: abs(actual_share - sum(model.get((kind, label), 0.0)
                                              for kind in ("comment", "reply")))
                for label in REACTIONS
                if eligible and 0 < (actual_share := sum(actual.get((kind, label), 0.0)
                                                          for kind in ("comment", "reply")))
                <= settings.rare_share
            },
        }
    eligible_losses = [row["jsd"] for row in cohorts.values() if row["eligible"]]
    if not eligible_losses:
        raise ValueError(f"{event.key}: no day-{day} cohort meets the minimum author support")
    group_loss = mean(eligible_losses)
    trees = jsd(probability(subtrees(observed, settings)), probability(subtrees(simulated, settings)))
    observed_replies = hourly_replies(observed, start)
    simulated_replies = hourly_replies(simulated, start)
    timing = reply_wasserstein(observed_replies, simulated_replies)
    counts = {}
    for kind, ref, pred in (
        ("comment", len(observed) - observed_replies.total(), len(simulated) - simulated_replies.total()),
        ("reply", observed_replies.total(), simulated_replies.total()),
    ):
        counts[kind] = {"observed": ref, "simulated": pred, "absolute_error": abs(ref - pred),
                        "log_error": abs(log1p(ref) - log1p(pred))}
    system_loss = (trees + timing) / 2
    return {"group_loss": group_loss, "system_loss": system_loss, "fitness": (group_loss + system_loss) / 2,
            "subtree_jsd": trees, "reply_wasserstein": timing, "counts": counts, "cohorts": cohorts}


def platform_mean(values):
    grouped = defaultdict(list)
    for platform, value in values:
        grouped[platform].append(value)
    return mean(mean(group) for group in grouped.values())


def paired_bootstrap(differences, draws, seed):
    """Rows contain one difference per platform and event, after averaging replicates."""
    grouped = defaultdict(list)
    for platform, event, difference in differences:
        grouped[event].append((platform, difference))
    clusters = list(grouped.values())
    if not clusters or draws < 1:
        raise ValueError("paired bootstrap requires events and positive draws")
    estimate = platform_mean((platform, diff) for platform, _, diff in differences)
    if len(clusters) == 1:
        return {"mean": estimate, "ci95": None, "events": 1}
    rng = Random(seed)
    samples = sorted(platform_mean(row for cluster in rng.choices(clusters, k=len(clusters))
                                   for row in cluster) for _ in range(draws))
    return {"mean": estimate,
            "ci95": [samples[int(0.025 * (draws - 1))], samples[int(0.975 * (draws - 1))]],
            "events": len(clusters)}


def coding_agreement(items):
    """Compare two independent human labels and the pilot codebook on a blinded sample."""
    if not items:
        raise ValueError("coding audit requires at least one item")
    left, right = Counter(), Counter()
    matched = auto_first = auto_second = 0
    for row in items:
        first, second, text = row["coder_1"], row["coder_2"], row["text"]
        if first not in REACTIONS or second not in REACTIONS or not isinstance(text, str):
            raise ValueError("coding audit requires text and two valid reaction labels")
        left[first] += 1
        right[second] += 1
        matched += first == second
        auto_first += reaction(text) == first
        auto_second += reaction(text) == second
    n = len(items)
    observed = matched / n
    expected = sum(left[label] * right[label] for label in REACTIONS) / (n * n)
    return {"items": n, "raw_agreement": observed,
            "cohen_kappa": (observed - expected) / (1 - expected) if expected < 1 else None,
            "codebook_agreement_coder_1": auto_first / n, "codebook_agreement_coder_2": auto_second / n}


def sample_digest(row):
    content = json.dumps([row["text"], row["parent_text"]], ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(content).hexdigest()


def audit_coded_sample(items, provenance=None):
    overall = coding_agreement(items)
    if provenance is None:
        return overall
    by_id = {row["sample_id"]: row for row in provenance}
    label_ids = {row["sample_id"] for row in items}
    if len(by_id) != len(provenance) or len(label_ids) != len(items) or label_ids != by_id.keys():
        raise ValueError("the labels and provenance must have the same unique sample IDs")
    groups = {axis: defaultdict(list) for axis in ("source", "platform", "cohort")}
    for item in items:
        origin = by_id[item["sample_id"]]
        if origin["sha256"] != sample_digest(item):
            raise ValueError(f"sample {item['sample_id']} differs from its provenance")
        for axis, buckets in groups.items():
            buckets[origin[axis]].append(item)
    return {**overall, **{
        f"by_{axis}": {group: coding_agreement(rows) for group, rows in sorted(buckets.items())}
        for axis, buckets in groups.items()
    }}


def blinded_sample(events, rollouts, size, seed, *, high_activity=3, balance_sources=False):
    """Draw day-2 messages and return a blinded sample and separate source metadata."""
    group_count = 3 if balance_sources else 2
    if size < group_count or size % group_count:
        raise ValueError(f"blinded sample size must be a positive multiple of {group_count}")
    if high_activity < 2:
        raise ValueError("high-activity threshold must be at least two")
    by_trace = {(event.platform, event.id): event for event in events}
    reference, generated, included = [], [], set()

    def add(target, scored, parents, event, message_provenance=None):
        by_id = {row.id: row.text for row in parents}
        for row in scored:
            origin = (message_provenance[row.id] if message_provenance is not None else
                      {"source": "observed", "cohort": event.cohort(row.actor, high_activity)})
            target.append((row.text, by_id[row.parent], {"platform": event.platform, **origin}))

    for result in rollouts:
        manifest = result["manifest"]
        key = manifest["platform"], manifest["event_id"]
        event = by_trace.get(key)
        if not result["complete"] or event is None or event.anchor != manifest["anchor"]:
            raise ValueError("sample requires complete rollouts matched to traces by platform, event and anchor")
        if key not in included:
            add(reference, event.day(2), (*event.seeds, *event.observed), event)
            included.add(key)
        timeline = tuple(Message(**row) for row in result["public"])
        start = event.anchor + DAY
        scored = (row for row in timeline if start <= row.at < start + DAY)
        add(generated, scored, (*event.seeds, *timeline), event, result["message_provenance"])

    rng = Random(seed)
    n = size // group_count
    pools = {"observed": reference, "simulated": generated}
    if balance_sources:
        pools = {"observed": reference, "abm": [], "llm": []}
        for item in generated:
            pools[item[2]["source"]].append(item)
    chosen = []
    for label, pool in pools.items():
        if len(pool) < n:
            raise ValueError(f"insufficient {label} messages for the requested sample size")
        chosen.extend(rng.sample(pool, n))
    rng.shuffle(chosen)
    items, provenance = [], []
    for index, (text, parent, origin) in enumerate(chosen, 1):
        item = {"sample_id": index, "text": text, "parent_text": parent,
                "coder_1": None, "coder_2": None}
        items.append(item)
        provenance.append({"sample_id": index, "sha256": sample_digest(item), **origin})
    return items, provenance
