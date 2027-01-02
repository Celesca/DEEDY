"""Calibration-only stochastic behavior and matched-budget routing."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from math import log2
from random import Random

from .data import COHORTS, DAY


ACTIONS = ("pass", "comment", "reply")
FEATURES = ("visible_replies", "thread_age", "time_since_action")
GENES = tuple(
    [f"cohort_{group}" for group in COHORTS] + list(FEATURES)
    + [f"entropy_{group}" for group in COHORTS] + ["threshold"]
)
GENE_MIN, GENE_MAX = -2.0, 2.0
PACING = 2.0


@dataclass(frozen=True)
class Action:
    kind: str = "pass"
    parent: str | None = None
    text: str = ""


@dataclass(frozen=True)
class Slot:
    at: int
    actor: str
    cohort: str


@dataclass
class Calibration:
    profiles: dict
    templates: dict
    max_text: int

    @classmethod
    def fit(cls, events, high_activity, max_text=280):
        profiles, templates = defaultdict(list), defaultdict(list)
        for event in events:
            if event.split != "calibration":
                continue
            for day in (1, 2):
                counts = defaultdict(Counter)
                authors = defaultdict(set)
                start = event.anchor + (day - 1) * DAY
                for message in event.day(day):
                    group = event.cohort(message.actor, high_activity)
                    kind = "comment" if message.parent == message.seed_id else "reply"
                    counts[group][kind] += 1
                    counts[group][(message.at - start) // 3600] += 1
                    authors[group].add(message.actor)
                    for key in ((event.platform, group, kind), (event.platform, None, kind)):
                        templates[key].append(message.text[:max_text].strip())
                profiles[event.platform, day].append((counts, authors))
        return cls(dict(profiles), {key: tuple(dict.fromkeys(texts))
                                   for key, texts in templates.items()}, max_text)

    def schedule(self, event, day, n, seed):
        rng = Random(f"schedule/{event.key}/{day}/{seed}")
        panel = self.profiles.get((event.platform, day))
        if not panel:
            raise ValueError(f"{event.platform}: no calibration traces")
        weights = [1 + sum(sum(counts.get(group, {}).get(kind, 0) for kind in ACTIONS[1:])
                           for counts, _ in panel)
                   for group in COHORTS]
        # Stable synthetic identities across days, including the potential newcomer cohort.
        roster_sizes = [
            max(1, round(sum(len(authors.get(group, ())) for phase in (1, 2)
                             for _, authors in self.profiles[event.platform, phase])
                         / sum(len(self.profiles[event.platform, phase]) for phase in (1, 2))))
            for group in COHORTS
        ]
        hour_weights = {
            group: [1 + sum(counts.get(group, {}).get(hour, 0) for counts, _ in panel)
                    for hour in range(24)]
            for group in COHORTS
        }
        start = event.anchor + (day - 1) * DAY
        slots = []
        for group in rng.choices(COHORTS, weights, k=n):
            hour = rng.choices(range(24), hour_weights[group], k=1)[0]
            actor = rng.randrange(roster_sizes[COHORTS.index(group)])
            slots.append(Slot(start + hour * 3600 + rng.randrange(3600),
                              f"sim:{group}:{actor}", group))
        return tuple(sorted(slots, key=lambda slot: (slot.at, slot.actor)))

    def distribution(self, platform, day, group, seeds, recent, directed_count):
        panel = self.profiles[platform, day]
        observed = [sum(counts.get(group, {}).get(kind, 0) for counts, _ in panel)
                    for kind in ACTIONS[1:]]
        # Public traces contain contributions but have no impressions. Pass is a
        # smoothed prior; a directed reply increases the reply weight.
        pass_weight = 1 + sum(observed) / 2
        comment_weight = (1 + observed[0]) if seeds and self.bank(platform, group, "comment") else 0
        reply_weight = ((1 + observed[1]) * (1 + min(directed_count, 3) / 2)
                        if recent and self.bank(platform, group, "reply") else 0)
        weights = (pass_weight, comment_weight, reply_weight)
        return tuple(weight / sum(weights) for weight in weights)

    def bank(self, platform, group, kind):
        return self.templates.get((platform, group, kind)) or self.templates.get((platform, None, kind))

    def act(self, platform, group, probabilities, seeds, recent, rng):
        kind = rng.choices(ACTIONS, probabilities, k=1)[0]
        if kind == "pass":
            return Action()
        parent = rng.choice(seeds) if kind == "comment" else rng.choice(recent)
        return Action(kind, parent.id, rng.choice(self.bank(platform, group, kind)))


def action_entropy(probabilities):
    return -sum(p * log2(p) for p in probabilities if p) / log2(len(ACTIONS))


def project_genome(genome, mode):
    if mode == "group_only":
        return tuple(genome[:3]) + (0.0,) * 6 + (genome[-1],)
    if mode == "context_only":
        return (0.0,) * 3 + tuple(genome[3:6]) + (genome[6],) * 3 + (genome[-1],)
    if mode in ("evolved", "windowed_rank"):
        return tuple(genome)
    raise ValueError(f"unknown genome mode {mode!r}")


def active_genes(mode):
    return {
        "evolved": tuple(range(len(GENES))),
        "group_only": (0, 1, 2, 9),
        "context_only": (3, 4, 5, 6, 9),
    }[mode]


class Router:
    def __init__(self, kind, calls, slots, seed, genome=None):
        if not 0 <= calls <= slots:
            raise ValueError("call budget must be between zero and the slot count")
        if kind not in ("abm", "uniform", "fixed", "entropy", "evolved", "group_only", "context_only",
                        "scheduled", "windowed_rank"):
            raise ValueError(f"unknown router {kind!r}")
        if kind == "abm" and calls:
            raise ValueError("ABM-only requires zero calls")
        self.calls = calls
        self.remaining = calls
        self.slots = slots
        self.kind = kind
        self.genome = None
        self.indices = frozenset()
        if kind == "uniform":
            self.indices = frozenset(Random(f"uniform/{seed}").sample(range(slots), calls))
        elif kind == "scheduled":
            indices = tuple(genome)
            if (len(indices) != calls or len(set(indices)) != calls
                    or any(type(index) is not int or not 0 <= index < slots for index in indices)):
                raise ValueError("scheduled routing requires distinct slot indices matching the quota")
            self.genome = tuple(sorted(indices))
            self.indices = frozenset(indices)
        elif kind in ("evolved", "group_only", "context_only", "windowed_rank"):
            self.genome = project_genome(genome, kind)
        self.window = -1
        self.past_scores = []

    def genome_score(self, cohort, features, entropy):
        group = COHORTS.index(cohort)
        return (self.genome[group]
                + sum(weight * value for weight, value in zip(self.genome[3:6], features))
                + self.genome[6 + group] * entropy)

    def choose_in_window(self, index, cohort, features, entropy):
        window = ((index + 1) * self.calls - 1) // self.slots
        if self.calls - self.remaining > window:
            return False, None, None
        if window != self.window:
            self.window, self.past_scores = window, []
        start = window * self.slots // self.calls
        size = (window + 1) * self.slots // self.calls - start
        position = index - start
        observe_until = size // 4
        deadline = 3 * (size - 1) // 4
        if position >= deadline:
            return True, None, None
        score = self.genome_score(cohort, features, entropy)
        rank = (sum((score > past) + 0.5 * (score == past) for past in self.past_scores)
                / len(self.past_scores)) if self.past_scores else 0.5
        self.past_scores.append(score)
        if position < observe_until:
            return False, None, None
        threshold = 0.8 - 0.6 * (position - observe_until) / (deadline - observe_until)
        return rank >= threshold, rank, threshold

    def choose(self, index, cohort, features, entropy):
        left = self.slots - index
        score, threshold = None, None
        decision = self.remaining == left
        if 0 < self.remaining < left:
            if self.kind in ("uniform", "scheduled"):
                decision = index in self.indices
            elif self.kind == "windowed_rank":
                decision, score, threshold = self.choose_in_window(index, cohort, features, entropy)
            else:
                group = COHORTS.index(cohort)
                if self.kind == "fixed":
                    score, threshold = (0.0, 0.5, 1.0)[group], 0.5
                elif self.kind == "entropy":
                    score, threshold = entropy, 0.55
                else:
                    score = self.genome_score(cohort, features, entropy)
                    threshold = self.genome[-1]
                threshold += PACING * (self.calls / self.slots - self.remaining / left)
                decision = score > threshold
        if self.remaining == 0:
            decision = False
        if decision:
            self.remaining -= 1
        return decision, score, threshold
