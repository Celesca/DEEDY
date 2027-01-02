#!/usr/bin/env python3
"""Reproduce the Avengers: Doomsday routing pilot from the labeled X export."""

import argparse
from collections import Counter
import csv
from dataclasses import asdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from backend.data import DAY, event_time, load_events
from backend.diagnostics import SupportSettings, observed_support
from backend.experiment import StudySettings, partitions, planned_study_calls, run_study
from backend.metrics import MetricSettings
from backend.openrouter import Completion, ModelSettings, Usage, build_prompt
from backend.policies import Action, Calibration, GENES
from backend.simulation import SimulationSettings, replay
from backend.trace import TraceStore


PANELS = (
    ("calibration", "kpop-demon-hunters", "KPop Demon Hunters", "t_6948f880a7356b89"),
    ("selection", "labubu-movie", "Labubu movie", "t_62e173c2adebaa66"),
    ("test", "avengers-doomsday", "Avengers: Doomsday", "t_0c04eb2e278df3f7"),
)
LOOKBACK_DAYS = 30
SEED_WINDOW_DAYS = 7
PARENT_RULE = (
    " Match the action to the target ID. A direct response to any s-prefixed ID is a comment,"
    " even when it reads like a reply. Use action reply only with an m-prefixed ID."
    " Use action pass with a null parent. Output the exact keys action, parent and text."
)


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
                    encoding="utf-8")


def normalize(csv_path, panels=PANELS):
    with csv_path.open(encoding="utf-8-sig", newline="") as source:
        rows = list(csv.DictReader(source))
    for row in rows:
        row["at"] = event_time(row["created_at"])
    visible = [row for row in rows if row["hidden"] == "False"]
    comments = [row for row in visible if row["depth"] != "0"]

    def message(row):
        return {
            "id": row["id"], "seed_id": row["seed_id"], "parent_id": row["parent_id"],
            "actor_key": row["author_id"], "at": row["at"], "text": row["text"],
            "language": row["lang"],
        }

    events = []
    coverage = {}
    for split, event_id, topic, anchor_id in panels:
        roots = [row for row in visible if row["topic"] == topic and row["depth"] == "0"]
        anchor = next(row["at"] for row in roots if row["id"] == anchor_id)
        seeds = [row for row in roots if anchor - SEED_WINDOW_DAYS * DAY <= row["at"] <= anchor]
        seed_ids = {row["id"] for row in seeds}
        topic_comments = [row for row in comments if row["topic"] == topic]
        messages = [row for row in topic_comments if row["seed_id"] in seed_ids]
        prior = Counter(row["author_id"] for row in comments
                        if anchor - LOOKBACK_DAYS * DAY <= row["at"] < anchor
                        and row["lang"] == "en" and row["text"].strip())
        events.append({
            "split": split, "event_id": event_id, "platform": "x", "anchor": anchor,
            "seeds": [message(row) for row in seeds],
            "messages": [message(row) for row in messages if row["at"] < anchor + 2 * DAY],
            "history": [{"actor_key": actor, "at": anchor - 1, "count": count}
                        for actor, count in sorted(prior.items())],
        })
        coverage[event_id] = {
            "topic": topic, "anchor_seed": anchor_id,
            "anchor_utc": datetime.fromtimestamp(anchor, tz=timezone.utc).isoformat(),
            "visible_topic_seeds": len(roots), "visible_topic_comments_and_replies": len(topic_comments),
            "included_seed_ids": sorted(seed_ids),
            "raw_window_messages": [sum(anchor + day * DAY <= row["at"] < anchor + (day + 1) * DAY
                                        for row in messages) for day in (0, 1)],
            "after_window": sum(row["at"] >= anchor + 2 * DAY for row in messages),
            "raw_sentiment_labels": dict(Counter(row["sentiment"] or "unlabeled"
                                                 for row in topic_comments)),
        }
    return {"events": events}, {"csv_records": len(rows), "topics": len({r["topic"] for r in rows}),
                                "coverage": coverage}


class LocalQwen:
    """Use the study's bounded prompt and action schema with an on-device model."""

    def __init__(self, checkpoint):
        import torch
        from transformers import AutoTokenizer, Qwen3VLForConditionalGeneration

        self.torch = torch
        self.device = "mps" if torch.backends.mps.is_available() else "cpu"
        self.dtype = torch.float16 if self.device == "mps" else torch.float32
        self.settings = ModelSettings(
            model=f"Qwen/Qwen3-VL-2B-Instruct@{checkpoint.name}", provider=f"local-{self.device}",
            max_output_tokens=96, prompt_price_per_million=0, completion_price_per_million=0,
        )
        self.tokenizer = AutoTokenizer.from_pretrained(checkpoint, local_files_only=True)
        self.model = Qwen3VLForConditionalGeneration.from_pretrained(
            checkpoint, local_files_only=True, dtype=self.dtype,
        ).to(self.device).eval()
        self.cache = {}
        self.raw_prompt_tokens = 0
        self.raw_completion_tokens = 0
        self.generation_seconds = 0.0

    def generate(self, messages):
        batch = self.tokenizer.apply_chat_template(
            messages, tokenize=True, add_generation_prompt=True, return_dict=True, return_tensors="pt",
        ).to(self.device)
        input_length = batch.input_ids.shape[-1]
        start = perf_counter()
        with self.torch.inference_mode():
            response = self.model.generate(
                **batch, max_new_tokens=self.settings.max_output_tokens, do_sample=False,
            )[0, input_length:].tolist()
        self.generation_seconds += perf_counter() - start
        self.raw_prompt_tokens += input_length
        self.raw_completion_tokens += len(response)
        text = self.tokenizer.decode(response, skip_special_tokens=True).strip()
        if text.startswith("```") and text.endswith("```") and "\n" in text:
            text = text.split("\n", 1)[1][:-3].strip()
        stop_ids = self.model.generation_config.eos_token_id
        if isinstance(stop_ids, int):
            stop_ids = [stop_ids]
        error = "incomplete_response" if not response or response[-1] not in stop_ids else None
        return text, input_length, len(response), error

    def decide(self, event, slot, seeds, feed, directed, conditioning, max_text):
        start = perf_counter()
        messages, aliases = build_prompt(self.settings, event, slot, seeds, feed, directed,
                                         conditioning, max_text)
        messages[0]["content"] += PARENT_RULE
        text, prompt_tokens, completion_tokens, error = self.cached_generation(messages)
        usage = Usage(prompt_tokens, completion_tokens, 0.0, model=self.settings.model,
                      provider=self.settings.provider, wall_seconds=perf_counter() - start)
        if prompt_tokens > self.settings.max_input_tokens:
            error = "provider_token_cap_exceeded"
        if error:
            return Completion(None, usage, error)
        try:
            value = json.loads(text)
            kind, alias, content = value["action"], value["parent"], value["text"]
            if not isinstance(kind, str) or not isinstance(content, str):
                raise ValueError
            if alias is not None and (not isinstance(alias, str) or alias not in aliases):
                return Completion(None, usage, "unknown_parent_alias")
        except (KeyError, TypeError, ValueError):
            return Completion(None, usage, "invalid_action_json")
        return Completion(Action(kind, aliases.get(alias), content.strip()), usage)

    def cached_generation(self, messages):
        key = tuple(message["content"] for message in messages)
        if key not in self.cache:
            self.cache[key] = self.generate(messages)
            if len(self.cache) % 10 == 0:
                print(f"Completed {len(self.cache)} unique local generations.", flush=True)
        return self.cache[key]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, default=ROOT / "data/deedy_x_replies_labeled_2026-12-31.csv")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--checkpoint", type=Path, help="local Qwen3-VL-2B-Instruct snapshot")
    args = parser.parse_args()
    started = perf_counter()
    args.output.mkdir(parents=True, exist_ok=False)
    dataset, audit = normalize(args.csv)
    dataset_path = args.output / "dataset.json"
    write_json(dataset_path, dataset)
    events = load_events(dataset_path, LOOKBACK_DAYS)
    metrics = MetricSettings(min_authors=3)
    support = SupportSettings(min_replies=4, min_roots=4)
    simulation = SimulationSettings(slots=48)
    panels = partitions(events, metrics, study=True, support=support)
    audit["csv_sha256"] = hashlib.sha256(args.csv.read_bytes()).hexdigest()
    for event in events:
        audit["coverage"][event.id].update(event.audit)
        audit["coverage"][event.id]["support"] = observed_support(
            event, metrics.high_activity, metrics.min_authors, support,
        )
    write_json(args.output / "audit.json", audit)
    if not args.checkpoint:
        return

    study = StudySettings(calls=2, evaluations=6, rollout_seeds=(17, 29), search_seeds=(41, 97))
    planned = planned_study_calls(panels, study, ())
    config = {
        "study": asdict(study), "simulation": asdict(simulation), "metrics": asdict(metrics),
        "support": asdict(support), "planned_slot_calls": planned, "genome_fields": GENES,
        "lookback_days": LOOKBACK_DAYS, "seed_window_days": SEED_WINDOW_DAYS,
    }
    write_json(args.output / "config.json", config)
    calibration = Calibration.fit(panels["calibration"], metrics.high_activity, simulation.max_text)
    llm = LocalQwen(args.checkpoint)
    config["llm"] = asdict(llm.settings)
    config["local_prompt_parent_rule"] = PARENT_RULE.strip()
    write_json(args.output / "config.json", config)
    print(f"Model ready on {llm.device}. Planned allocations {planned}.", flush=True)

    def freeze(value):
        write_json(args.output / "frozen.json", value)
        print("Policies frozen. Scoring the Doomsday event.", flush=True)

    with TraceStore(args.output / "trace.sqlite") as store:
        report = run_study(panels, calibration, simulation, metrics, study, store, llm, (), freeze)
        rollout_ids = [row[0] for row in store.db.execute("SELECT id FROM rollouts")]
        verified = [replay(store, identifier) for identifier in rollout_ids]
    summary = {
        "replayed_rollouts": len(verified),
        "all_rollouts_complete": all(row["complete"] for row in verified),
        "verified_decisions": sum(row["decisions"] for row in verified),
        "verified_slot_calls": sum(row["usage"]["calls"] for row in verified),
        "unique_model_generations": len(llm.cache),
        "unique_prompt_tokens": llm.raw_prompt_tokens,
        "unique_completion_tokens": llm.raw_completion_tokens,
        "generation_wall_seconds": llm.generation_seconds,
        "run_wall_seconds": perf_counter() - started,
    }
    if not summary["all_rollouts_complete"] or summary["verified_slot_calls"] != planned:
        raise RuntimeError("study ledger does not match the planned calls")
    write_json(args.output / "report.json", {"configuration": config, "verification": summary, **report})
    print(json.dumps(summary), flush=True)


if __name__ == "__main__":
    main()
