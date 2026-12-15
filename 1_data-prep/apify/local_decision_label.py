"""Label Bluesky posts with an open-weight decision model on a local GPU (no API).

Builds the same state and question as label_all_comments.py --source bluesky
--batch-size 1 (one post per state, the Bluesky spec's four labels) and answers it
in-process with one of two System One-style decision models:

  darwin  FINAL-Bench/Darwin-27B-ZTC-v5  (BF16, ~54 GB: split over every visible GPU)
  clef    Cloudflare/clef-flash          (BF16, ~19 GB: one GPU)

Input is a CSV with the columns of export_human_sample.py (key, topic,
sentiment_target, text, replying_to, quoting). Output is JSONL, one row per post:
key, topic, sentiment, probabilities, model. Rows hold no text. Reruns skip
(key, topic) pairs already in the output.

  python local_decision_label.py --backend clef --model-dir models/clef-flash \
      --input human_sample.csv --out labels_clef.jsonl
  python local_decision_label.py --backend darwin --dry-run --input human_sample.csv --out x.jsonl
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
import time
from pathlib import Path

from label_all_comments import BLUESKY_SPEC, render, topic_header

SPEC = BLUESKY_SPEC
QID = "c0"


def read_rows(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as f:
        return [{"key": r["key"], "topic": r["topic"], "target": r["sentiment_target"], "text": r["text"],
                 "context": r.get("replying_to", ""), "quoting": r.get("quoting", "")} for r in csv.DictReader(f)]


def request_for(row: dict, topics: dict[str, dict]) -> tuple[str, dict]:
    state = topic_header(topics[row["topic"]]) + "\n" + render(QID, row)
    question = {"type": "choice", "instructions": SPEC.instructions.format(qid=QID), "criteria": SPEC.criteria}
    return state, question


def darwin_labeler(model_dir: Path, batch_size: int):
    import torch
    sys.path.insert(0, str(model_dir))
    from autojev import model as autojev_model
    from autojev.model import DecisionModel, answer

    # DecisionModel puts the whole backbone on one device; 54 GB does not fit a 40 GB A100.
    # Load the backbone across the visible GPUs instead, and put the readout where the last layer is.
    original = autojev_model.Qwen3_5TextModel.from_pretrained.__func__

    def sharded(cls, *args, **kwargs):
        return original(cls, *args, device_map="auto", **kwargs)

    autojev_model.Qwen3_5TextModel.from_pretrained = classmethod(sharded)

    class ShardedDecisionModel(DecisionModel):
        def to(self, *args, **kwargs):  # the backbone is already placed by device_map
            self.readout.to("cuda:0")
            # accelerate returns the backbone output on the input device; move it to the readout either way
            self.readout.register_forward_pre_hook(lambda module, inputs: (inputs[0].to(module.weight.device),))
            return self

    model = ShardedDecisionModel(checkpoint=model_dir, device="cuda").eval()
    print(f"darwin loaded: temperature={model.temperature} devices={sorted(set(map(str, model.backbone.hf_device_map.values())))}",
          flush=True)

    def label(requests: list[tuple[str, dict]]) -> list[dict]:
        decisions = [{"state": s, "question": q} for s, q in requests]
        with torch.inference_mode():
            distributions = model.predict(decisions, batch_size=batch_size)
        return [answer(d["question"], p) for d, p in zip(decisions, distributions)]

    return label


def clef_labeler(model_dir: Path, batch_size: int):
    sys.path.insert(0, str(model_dir))
    from joint_schema_model import load_release_model, systemone

    model, processor = load_release_model(model_dir, device="cuda")
    print("clef loaded", flush=True)

    def label(requests: list[tuple[str, dict]]) -> list[dict]:
        out = []
        for state, question in requests:
            response = systemone(model, processor, {"model": "clef-flash", "state": state, "questions": {QID: question}})
            out.append(response["answers"][QID])
        return out

    return label


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--backend", choices=["darwin", "clef"], required=True)
    parser.add_argument("--model-dir", type=Path)
    parser.add_argument("--input", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--topics", type=Path, default=Path(__file__).resolve().parent.parent / "bluesky" / "topics.json",
                        help="topics.json with each topic's sentiment target and background")
    parser.add_argument("--batch-size", type=int, default=8, help="posts per forward pass (darwin)")
    parser.add_argument("--dry-run", action="store_true", help="print the first request and exit")
    args = parser.parse_args()

    rows = read_rows(args.input)
    topics = {t["slug"]: t for t in json.loads(args.topics.read_text(encoding="utf-8"))}
    done = set()
    if args.out.exists():
        done = {(d["key"], d["topic"]) for d in map(json.loads, args.out.read_text(encoding="utf-8").splitlines()) if d}
    pending = [r for r in rows if (r["key"], r["topic"]) not in done]  # a post can sit in two topics
    print(f"backend={args.backend} rows={len(rows)} done={len(done)} pending={len(pending)}", flush=True)
    if args.dry_run:
        state, question = request_for(rows[0], topics)
        print(state, "\n", json.dumps(question, indent=1), sep="")
        return
    if not pending:
        return

    label = (darwin_labeler if args.backend == "darwin" else clef_labeler)(args.model_dir, args.batch_size)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    start = time.time()
    with args.out.open("a", encoding="utf-8") as f:
        for i in range(0, len(pending), args.batch_size):
            chunk = pending[i:i + args.batch_size]
            for row, ans in zip(chunk, label([request_for(r, topics) for r in chunk])):
                f.write(json.dumps({"key": row["key"], "topic": row["topic"], "sentiment": ans["choice"],
                                    "probabilities": ans["probabilities"], "model": args.backend,
                                    "prompt_version": SPEC.prompt_version + "-single"}) + "\n")
            f.flush()
            n = i + len(chunk)
            print(f"{n}/{len(pending)} posts, {n / (time.time() - start):.2f} posts/s", flush=True)


if __name__ == "__main__":
    main()
