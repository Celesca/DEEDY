"""Local trace adapters, chronological partitions, and coverage audits."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
from heapq import heappop, heappush
from itertools import groupby
import json
from pathlib import Path


DAY = 86_400
COHORTS = ("no_history", "low", "high")
REACTIONS = ("support", "opposition", "question", "other")
SPLITS = ("calibration", "selection", "test")


@dataclass(frozen=True)
class Message:
    id: str
    seed_id: str
    at: int
    actor: str
    parent: str | None
    text: str
    language: str = "en"


@dataclass(frozen=True)
class Event:
    platform: str
    id: str
    anchor: int
    split: str
    seeds: tuple[Message, ...]
    observed: tuple[Message, ...]
    prior_counts: dict[str, int]
    audit: dict[str, int]

    @property
    def key(self):
        return f"{self.platform}/{self.id}"

    def day(self, number):
        start = self.anchor + (number - 1) * DAY
        return tuple(message for message in self.observed if start <= message.at < start + DAY)

    def cohort(self, actor, high_activity):
        count = self.prior_counts.get(actor, 0)
        return COHORTS[0 if count == 0 else 1 if count < high_activity else 2]


def event_time(value):
    if type(value) is int:
        # Validate the timestamp range used by ISO-based source exports.
        datetime.fromtimestamp(value, tz=timezone.utc)
        return value
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("timestamps require an explicit timezone")
    return int(parsed.timestamp())


def required_string(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("expected a nonempty string")
    return value.strip()


def source_fields(platform, row):
    if platform == "x":
        return (
            row.get("conversation_id"), row.get("created_at"),
            row.get("author_id"), row.get("lang"), row.get("text"),
            next((ref.get("id") for ref in (row.get("referenced_tweets") or [])
                  if isinstance(ref, dict) and ref.get("type") == "replied_to"), None),
        )
    actor = row.get("from") or {}
    parent = row.get("parent")
    return (
        row.get("post_id"), row.get("created_time"), actor.get("id"),
        row.get("language"), row.get("message"),
        parent.get("id") if isinstance(parent, dict) else parent,
    )


def normalize_row(platform, row, actor_keys, is_seed, audit):
    if not isinstance(row, dict):
        audit["invalid_message_fields"] += 1
        return None
    seed, timestamp, source_actor, language, text, parent = source_fields(platform, row)
    try:
        at = event_time(row.get("at", timestamp))
    except (AttributeError, TypeError, ValueError, OSError, OverflowError):
        audit["missing_or_invalid_time"] += 1
        return None
    audit["timed"] += 1
    actor = row.get("actor_key") or (actor_keys.get(str(source_actor)) if source_actor is not None else None)
    if not isinstance(actor, str) or not actor.strip():
        audit["missing_actor"] += 1
        return None
    audit["with_actor"] += 1
    language = row.get("language", language)
    if not isinstance(language, str) or language.lower().split("-")[0] != "en":
        audit["non_english_or_unmarked"] += 1
        return None
    audit["english"] += 1
    try:
        message_id = required_string(row.get("id"))
        seed_id = message_id if is_seed else required_string(row.get("seed_id", seed))
        if not is_seed:
            # Top-level Facebook exports may omit parent. X requires replied_to.
            parent = row.get("parent_id", parent)
            if parent is None and platform == "facebook" and row.get("kind") != "reply":
                parent = seed_id
            parent = required_string(parent)
        return Message(message_id, seed_id, at, actor.strip(), None if is_seed else parent,
                       required_string(row.get("text", text)))
    except ValueError:
        audit["invalid_message_fields"] += 1
        return None


def resolve_messages(rows, seeds, anchor, audit):
    published = {seed.id: seed for seed in seeds}
    seed_ids = set(published)
    records = sorted((row for row in rows if row.parent is not None), key=lambda row: (row.at, row.id))
    observed = []
    for at, group in groupby(records, key=lambda row: row.at):
        pending = {row.id: row for row in group}
        children = defaultdict(list)
        ready = []
        for row in list(pending.values()):
            if row.seed_id not in seed_ids:
                audit["unknown_seed"] += 1
                del pending[row.id]
            elif row.parent in published:
                heappush(ready, row.id)
            else:
                children[row.parent].append(row.id)
        # Stable ID order within a timestamp, with parents committed before their children.
        while ready:
            row = pending[heappop(ready)]
            parent = published[row.parent]
            if parent.seed_id != row.seed_id:
                continue
            del pending[row.id]
            published[row.id] = row
            observed.append(row)
            for child in children[row.id]:
                heappush(ready, child)
            day = (at - anchor) // DAY + 1
            if day <= 2:
                audit[f"day_{day}"] += 1
        audit["unmatched_parent"] += len(pending)
    return observed


def load_event(raw, lookback_days):
    platform = required_string(raw["platform"])
    if platform not in ("x", "facebook"):
        raise ValueError(f"Unsupported platform {platform!r}")
    anchor = event_time(raw["anchor"])
    actor_keys = raw.get("author_keys", {})
    audit = Counter(dict.fromkeys((
        "input_seeds", "input_messages", "timed", "missing_or_invalid_time",
        "with_actor", "missing_actor", "english", "non_english_or_unmarked",
        "invalid_message_fields", "duplicate_id", "unmatched_parent", "unknown_seed",
        "post_cutoff_seed", "before_anchor", "day_1", "day_2", "day_2_actor_keys",
        "day_2_with_history", "lookback_actors", "history_outside_lookback",
    ), 0))
    rows = {}
    for is_seed, field in ((True, "seeds"), (False, "messages")):
        for row in raw.get(field, []):
            audit["input_seeds" if is_seed else "input_messages"] += 1
            message = normalize_row(platform, row, actor_keys, is_seed, audit)
            if message is None:
                continue
            if is_seed and message.at > anchor:
                audit["post_cutoff_seed"] += 1
                continue
            if not is_seed and message.at < anchor:
                audit["before_anchor"] += 1
                continue
            if message.id in rows:
                audit["duplicate_id"] += 1
                continue
            rows[message.id] = message
    seeds = tuple(sorted((row for row in rows.values() if row.parent is None),
                         key=lambda row: (row.at, row.id)))
    observed = resolve_messages(rows.values(), seeds, anchor, audit)

    prior_counts = Counter()
    for row in raw.get("history", []):
        at = event_time(row["at"])
        if anchor - lookback_days * DAY <= at < anchor:
            count = row.get("count", 1)
            if type(count) is not int or count < 1:
                raise ValueError("history counts must be positive integers")
            prior_counts[required_string(row["actor_key"])] += count
        else:
            audit["history_outside_lookback"] += 1
    day_2_authors = {row.actor for row in observed if anchor + DAY <= row.at < anchor + 2 * DAY}
    audit["lookback_actors"] = len(prior_counts)
    audit["day_2_actor_keys"] = len(day_2_authors)
    audit["day_2_with_history"] = len(day_2_authors & prior_counts.keys())
    return Event(platform, required_string(raw["event_id"]), anchor,
                 required_string(raw["split"]), seeds, tuple(observed), dict(prior_counts), dict(audit))


def load_events(path, lookback_days=30):
    if lookback_days < 1:
        raise ValueError("lookback must be positive")
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    events = sorted((load_event(row, lookback_days) for row in data["events"]),
                    key=lambda event: (event.anchor, event.id, event.platform))
    if not events:
        raise ValueError("dataset has no traces")
    if len({event.key for event in events}) != len(events):
        raise ValueError("duplicate event/platform trace")
    assignments = {}
    anchors = {}
    for event in events:
        if event.split not in SPLITS:
            raise ValueError(f"{event.key}: unknown split {event.split!r}")
        if assignments.setdefault(event.id, event.split) != event.split:
            raise ValueError(f"{event.id}: cross-platform traces must share a split")
        anchors.setdefault(event.split, []).append(event.anchor)
    windows = [anchors[split] for split in SPLITS if split in anchors]
    if any(max(earlier) >= min(later) for earlier, later in zip(windows, windows[1:])):
        raise ValueError("splits must be strictly chronological")
    return events


