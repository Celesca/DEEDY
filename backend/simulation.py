"""Deterministic activation and feed with a shared, replayable state transition."""

from bisect import bisect_right
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from random import Random
from time import perf_counter

from .data import DAY, Message
from .diagnostics import routing_diagnostics
from .policies import Action, Router, Slot, action_entropy


@dataclass(frozen=True)
class SimulationSettings:
    slots: int = 24
    feed_size: int = 6
    directed_size: int = 3
    max_text: int = 280
    warmup_days: int = 1

    def __post_init__(self):
        if min(self.slots, self.feed_size, self.directed_size, self.max_text) < 1:
            raise ValueError("slots, feed sizes and maximum text length must be positive")
        if type(self.warmup_days) is not int or self.warmup_days not in (0, 1):
            raise ValueError("warmup_days must be zero or one")

    @property
    def scored_day(self):
        return self.warmup_days + 1


@dataclass(frozen=True)
class Rollout:
    id: str
    public: tuple[Message, ...]
    cohorts: dict[str, str]
    usage: dict
    routing: dict


class Timeline:
    def __init__(self, seeds, settings, delay, delay_start):
        self.seeds = seeds
        self.seed_ids = frozenset(seed.id for seed in seeds)
        self.settings = settings
        self.delay = delay
        self.delay_start = delay_start
        self.published = {seed.id: seed for seed in seeds}
        self.posts, self.times = [], []
        self.replies = defaultdict(lambda: ([], []))
        self.last_action = {}

    def observe(self, slot):
        limit = bisect_right(self.times, slot.at)
        recent = self.posts[max(0, limit - self.settings.feed_size):limit][::-1]
        times, replies = self.replies[slot.actor]
        end = bisect_right(times, slot.at)
        directed = replies[max(0, end - self.settings.directed_size):end][::-1]
        feed = tuple(dict.fromkeys(directed + recent))
        return feed, frozenset(message.id for message in directed)

    def features(self, slot, feed):
        replies = sum(message.parent not in self.seed_ids for message in feed)
        newest = max((message.at for message in feed), default=max(seed.at for seed in self.seeds))
        return (
            min(replies / (self.settings.feed_size + self.settings.directed_size), 1.0),
            min((slot.at - newest) / DAY, 1.0),
            min((slot.at - self.last_action.get(slot.actor, slot.at - DAY)) / DAY, 1.0),
        )

    def validate(self, action, feed):
        if action.kind == "pass":
            return None if action.parent is None and not action.text else "invalid_pass"
        if action.kind not in ("comment", "reply"):
            return "invalid_action"
        if not action.text.strip() or len(action.text) > self.settings.max_text:
            return "invalid_text"
        if action.kind == "comment" and action.parent not in self.seed_ids:
            return "invalid_seed"
        if action.kind == "reply" and all(row.id != action.parent for row in feed):
            return "invisible_parent"
        return None

    def message(self, action, position, slot):
        if action.kind == "pass":
            return None
        message_id = f"sim-message:{position}"
        while message_id in self.published:
            message_id = "_" + message_id
        parent = self.published[action.parent]
        return Message(message_id, parent.seed_id, slot.at, slot.actor, parent.id, action.text)

    def publish(self, message):
        if message is None:
            return
        parent = self.published[message.parent]
        visible_at = message.at + (self.delay if message.at >= self.delay_start else 0)
        if parent.id not in self.seed_ids:
            times, posts = self.replies[parent.actor]
            times.append(visible_at)
            posts.append(message)
        self.published[message.id] = message
        self.posts.append(message)
        self.times.append(visible_at)
        self.last_action[message.actor] = message.at


def day_one_context(event):
    rows = event.day(1)
    counts = Counter("comment" if row.parent == row.seed_id else "reply" for row in rows)
    count = min(4, len(rows))
    examples = [rows[(i * len(rows)) // count].text for i in range(count)]
    return {"comments": counts["comment"], "replies": counts["reply"], "examples": examples}


def summarize_usage(entries, wall_seconds=0.0):
    calls = [entry for entry in entries if entry["route"] == "llm"]
    usable = [entry["usage"] for entry in calls]
    failures = Counter(entry["fallback"] for entry in calls if entry["fallback"])
    return {
        "calls": len(calls), "failures": sum(failures.values()), "fallback_reasons": dict(failures),
        "unreported_cost_calls": sum(row["cost"] is None for row in usable),
        "unreported_token_calls": sum(row["prompt_tokens"] is None or row["completion_tokens"] is None
                                      for row in usable),
        "known_cost": sum(row["cost"] or 0 for row in usable),
        "known_prompt_tokens": sum(row["prompt_tokens"] or 0 for row in usable),
        "known_completion_tokens": sum(row["completion_tokens"] or 0 for row in usable),
        "llm_wall_seconds": sum(row["wall_seconds"] for row in usable),
        "wall_seconds": wall_seconds,
    }


def rollout(event, calibration, settings, store, *, seed, kind, calls=0, llm=None, genome=None,
            condition="zero_shot", delay=0, tag=None):
    if not event.seeds:
        raise ValueError(f"{event.key}: launch seed required")
    if condition not in ("zero_shot", "one_day") or delay < 0:
        raise ValueError("unknown conditioning or negative feed delay")
    if condition == "one_day" and not settings.warmup_days:
        raise ValueError("observed day-one context requires scoring day two")
    if calls and llm is None:
        raise ValueError("positive call budget requires OpenRouter")
    if calibration.max_text != settings.max_text:
        raise ValueError("calibration and simulation text limits must match")
    start = perf_counter()
    scored_day = settings.scored_day
    schedules = tuple(calibration.schedule(event, day, settings.slots, seed)
                      for day in range(1, scored_day + 1))
    router = Router(kind, calls, settings.slots, f"{event.key}/{seed}", genome)
    manifest = {
        "event_id": event.id, "platform": event.platform, "split": event.split,
        "anchor": event.anchor, "replicate": seed, "kind": kind, "genome": router.genome,
        "calls": calls, "condition": condition, "delay_seconds": delay, "tag": tag,
        "settings": asdict(settings), "seeds": [asdict(message) for message in event.seeds],
        "schedule": [[asdict(slot) for slot in phase] for phase in schedules],
        "model": asdict(llm.settings) if llm and calls else None,
    }
    identifier = store.begin(manifest)
    timeline = Timeline(event.seeds, settings, delay, event.anchor + settings.warmup_days * DAY)
    conditioning = day_one_context(event) if condition == "one_day" else None
    decisions = []
    cohorts = {}
    for day, schedule in enumerate(schedules, 1):
        for index, slot in enumerate(schedule):
            position = (day - 1) * settings.slots + index
            cohorts[slot.actor] = slot.cohort
            feed, directed = timeline.observe(slot)
            probabilities = calibration.distribution(event.platform, day, slot.cohort,
                                                      event.seeds, feed, len(directed))
            features = timeline.features(slot, feed)
            entropy = action_entropy(probabilities)
            available_calls = router.remaining if day == scored_day else 0
            routed, score, threshold = (router.choose(index, slot.cohort, features, entropy)
                                        if day == scored_day else (False, None, None))
            usage, fallback, action = None, None, None
            if routed:
                completion = llm.decide(event, slot, event.seeds, feed, directed, conditioning,
                                        settings.max_text)
                usage = asdict(completion.usage)
                action = completion.action
                fallback = completion.error or (
                    timeline.validate(action, feed) if action is not None else "missing_action"
                )
            if not routed or fallback:
                rng = Random(f"abm/{event.key}/{seed}/{position}")
                action = calibration.act(event.platform, slot.cohort, probabilities, event.seeds, feed, rng)
            invalid = timeline.validate(action, feed)
            if invalid:
                raise RuntimeError(f"stochastic action violated contract: {invalid}")
            message = timeline.message(action, position, slot)
            entry = {
                "position": position, "day": day, **asdict(slot),
                "visible_ids": [seed.id for seed in event.seeds] + [row.id for row in feed],
                "directed_ids": sorted(directed), "probabilities": probabilities,
                "features": features, "entropy": entropy, "score": score, "threshold": threshold,
                "calls_left_before": available_calls, "route": "llm" if routed else "abm",
                "fallback": fallback, "usage": usage, "action": asdict(action),
                "public_id": message.id if message else None,
            }
            store.append(identifier, position, entry)
            timeline.publish(message)
            decisions.append(entry)
    if router.remaining:
        raise RuntimeError("rollout did not consume its call quota")
    store.finish(identifier)
    return Rollout(identifier, tuple(timeline.posts), cohorts,
                   summarize_usage(decisions, perf_counter() - start),
                   routing_diagnostics(decisions, anchor=event.anchor, slots=settings.slots,
                                       seed_count=len(event.seeds), scored_day=scored_day))


def replay(store, identifier, *, include_message_provenance=False):
    manifest, complete, entries = store.read(identifier)
    settings = SimulationSettings(**manifest["settings"])
    seeds = tuple(Message(**row) for row in manifest["seeds"])
    schedule = [row for phase in manifest["schedule"] for row in phase]
    timeline = Timeline(seeds, settings, manifest["delay_seconds"],
                        manifest["anchor"] + settings.warmup_days * DAY)
    router = Router(manifest["kind"], manifest["calls"], settings.slots,
                    f"{manifest['platform']}/{manifest['event_id']}/{manifest['replicate']}",
                    manifest["genome"])
    if len(entries) > len(schedule) or (complete and len(entries) != len(schedule)):
        raise ValueError("invalid replay length")
    for position, (row, scheduled) in enumerate(zip(entries, schedule)):
        slot = Slot(**scheduled)
        day = position // settings.slots + 1
        feed, directed = timeline.observe(slot)
        expected = [seed.id for seed in seeds] + [message.id for message in feed]
        features = timeline.features(slot, feed)
        entropy = action_entropy(row["probabilities"])
        available_calls = router.remaining if day == settings.scored_day else 0
        routed, score, threshold = (
            router.choose(position % settings.slots, slot.cohort, features, entropy)
            if day == settings.scored_day else (False, None, None)
        )
        action = Action(**row["action"])
        if (row["position"] != position or row["day"] != day
                or any(row[key] != value for key, value in scheduled.items())
                or row["visible_ids"] != expected or row["directed_ids"] != sorted(directed)
                or tuple(row["features"]) != features or row["entropy"] != entropy
                or row["score"] != score or row["threshold"] != threshold
                or row["route"] != ("llm" if routed else "abm")
                or row["calls_left_before"] != available_calls
                or (row["usage"] is not None) != routed or timeline.validate(action, feed)):
            raise ValueError(f"invalid action ledger at position {position}")
        message = timeline.message(action, position, slot)
        if row["public_id"] != (message.id if message else None):
            raise ValueError(f"invalid commit ID at position {position}")
        timeline.publish(message)
    if complete and router.remaining:
        raise ValueError("invalid replay call count")
    result = {
        "manifest": manifest, "complete": complete, "decisions": len(entries),
        "public": [asdict(message) for message in timeline.posts], "usage": summarize_usage(entries),
        "routing": routing_diagnostics(entries, anchor=manifest["anchor"], slots=settings.slots,
                                       seed_count=len(seeds), scored_day=settings.scored_day),
    }
    if include_message_provenance:
        result["message_provenance"] = {
            row["public_id"]: {"cohort": row["cohort"],
                               "source": "llm" if row["route"] == "llm" and not row["fallback"] else "abm"}
            for row in entries if row["public_id"] is not None
        }
    return result
