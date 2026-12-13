#!/usr/bin/env python3
"""Leave-one-campaign-out multi-objective calibration of DEEDY's public tier.

Genome: public-tier dynamics coefficients plus a baseline sentiment prior that
is shared across campaigns (so no held-out sentiment leaks into the run).
With --library, the genome also picks a KOL configuration (grounding,
language, frame, critical stance, model) whose pre-generated LLM reactions
seed the cascade roots for each campaign, plus a gain that turns the panel's
mean sentiment into the message signal. The LLM is never called here.
Objectives, averaged over training campaigns and seeds (both minimized):
  f1  Jensen-Shannon distance between simulated and authentic sentiment shares
  f2  cascade-shape error against observed reply trees: mean of
      |largest-thread share|, |reply share| and |max depth| / 10 differences

Each fold evolves on four campaigns and then scores every Pareto solution on
the fifth, alongside a hand-set baseline that uses the same non-leaky prior.
"""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import time
from collections import defaultdict
from multiprocessing import Pool
from pathlib import Path

import numpy as np
from pymoo.algorithms.moo.moead import MOEAD
from pymoo.algorithms.moo.nsga2 import NSGA2
from pymoo.algorithms.moo.sms import SMSEMOA
from pymoo.util.nds.non_dominated_sorting import NonDominatedSorting
from pymoo.util.ref_dirs import get_reference_directions
from pymoo.core.callback import Callback
from pymoo.core.problem import Problem
from pymoo.optimize import minimize

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "MiroFish_App" / "experiments"))
import run_paper_pilot as pilot  # noqa: E402
from reply_tree_check import tree_metrics  # noqa: E402

DATA = ROOT / "1_data-prep"
REPLIES = DATA / "crawl4ai-comments-query" / "output" / "replies"
REPLY_FILES = {
    "KFC Bucket Ware": ["facebook_kfc-bucket-ware", "tiktok_kfc-bucket-ware"],
    "MK Buffet": ["facebook_mk-buffet"],
    "วิ่งแลกแว่น | Top Charoen": ["facebook_top-charoen"],
    "ไทยช่วยไทยพลัส": ["facebook_thai-chuai-thai-plus", "tiktok_thai-chuai-thai-plus"],
    "Parameter Gelato": ["tiktok_parameter-gelato"],
}
FEED, NETWORK = "interest", "post_affiliation_proxy"

# name, lower, upper. Prior genes are unnormalized (neg, pos) weights.
GENES = [
    ("engage_bias", -4.0, 0.0),
    ("engage_feed_size", 0.0, 1.0),
    ("engage_influence", 0.0, 1.0),
    ("engage_disagreement", 0.0, 1.0),
    ("own_plus_social", 0.3, 1.2),
    ("score_noise", 0.05, 0.6),
    ("social_weight_interest", 0.0, 0.78),
    ("root_share", 0.005, 0.1),
    ("toplevel_prob", 0.0, 1.0),
    ("prior_negative", 0.0, 0.6),
    ("prior_positive", 0.0, 0.8),
]
# With a KOL library, each discrete gene is a real in [0, 1) floored to an
# index into its options; kol_gain scales the panel's mean sentiment into the
# message signal every public agent receives.
KOL_AXES = ("grounding", "language", "frame", "stance", "model")
KOL_GENES = [(f"kol_{axis}", 0.0, 0.999) for axis in KOL_AXES] + [("kol_gain", 0.0, 1.0)]
SENTIMENT_VALUE = {"negative": -1, "neutral": 0, "positive": 1}


def gene_list(library) -> list[tuple[str, float, float]]:
    return GENES + (KOL_GENES if library else [])


def load_library(paths: list[Path]) -> dict:
    """{"options": {axis: [...]}, "cells": {(campaign, g, l, f, s, model): [[root states], ...]}}"""
    cells: dict[tuple, list[list[int]]] = defaultdict(list)
    for path in paths:
        for record in pilot.read_jsonl(path):
            if not record.get("agents"):
                continue
            roots = [SENTIMENT_VALUE[a["sentiment"]] for a in record["agents"]
                     if a.get("action") != "silence" and a.get("sentiment") in SENTIMENT_VALUE]
            key = (record["campaign"], record["grounding"], record["language"],
                   record["frame"], record["stance"], record["model"])
            cells[key].append(roots)
    options = {axis: sorted({k[i + 1] for k in cells}, key=str) for i, axis in enumerate(KOL_AXES)}
    options["frame"] = [f for f in options["frame"] if f != "none"]
    return {"options": options, "cells": dict(cells)}


def decode(x: np.ndarray, library) -> tuple[pilot.SimParams, dict | None]:
    params = to_params(x[: len(GENES)])
    if not library:
        return params, None
    kol = {axis: library["options"][axis][int(v * len(library["options"][axis]))]
           for axis, v in zip(KOL_AXES, x[len(GENES):])}
    if kol["grounding"] == "name_only":
        kol["frame"] = "none"
    kol["gain"] = float(x[-1])
    return params, kol


def kol_inputs(library, kol, campaign: str, seed: int) -> tuple[list[int] | None, float]:
    """Root states and message signal for one simulation, from one library sample."""
    if not kol:
        return None, 0.0
    samples = library["cells"].get((campaign, kol["grounding"], kol["language"], kol["frame"],
                                    kol["stance"], kol["model"]))
    if not samples:
        return None, 0.0
    roots = samples[seed % len(samples)]
    mean = statistics.fmean(roots) if roots else 0.0
    return roots or None, kol["gain"] * mean


def observed_shapes() -> dict[str, dict[str, float]]:
    """Per-campaign mean of per-post reply-tree metrics, all platforms pooled."""
    out = {}
    for campaign, stems in REPLY_FILES.items():
        posts = defaultdict(list)
        for stem in stems:
            for row in pilot.read_jsonl(REPLIES / f"{stem}.jsonl"):
                posts[str(row.get("post_url") or "")].append(row)
        metrics = [tree_metrics(rows) for rows in posts.values()]
        out[campaign] = {
            key: statistics.fmean(m[key] for m in metrics)
            for key in ("largest_cascade_share", "cascade_depth", "reply_share")
        }
    return out


def to_params(x: np.ndarray) -> pilot.SimParams:
    values = dict(zip((g[0] for g in GENES), map(float, x)))
    neg, pos = values.pop("prior_negative"), values.pop("prior_positive")
    neu = max(0.0, 1.0 - neg - pos)
    total = neg + neu + pos
    return pilot.SimParams(baseline_prior=(neg / total, neu / total, pos / total), **values)


def shape_of(sim: pilot.SimState) -> dict[str, float]:
    largest, depth, _, _ = pilot.cascade_metrics(sim.engaged, sim.parent, sim.engagement_tick)
    replies = sum(1 for node in sim.engaged if sim.parent.get(node) is not None)
    return {
        "largest_cascade_share": largest,
        "cascade_depth": depth,
        "reply_share": replies / max(1, len(sim.engaged)),
    }


def score(profile, observed, params, population, seeds, library=None, kol=None) -> tuple[float, float, dict]:
    f1s, f2s, negs = [], [], []
    for seed in seeds:
        roots, signal = kol_inputs(library, kol, profile.name, seed)
        config = pilot.SimulationConfig(
            campaign=profile.name, feed=FEED, network=NETWORK, population=population, seed=seed,
            message_signal=signal,
        )
        sim = pilot.simulate(profile, config, params, root_states=roots)
        shares = pilot.sentiment_distribution([sim.states[n] for n in sorted(sim.engaged)])
        f1s.append(pilot.js_distance(profile.target_distribution, shares))
        shape = shape_of(sim)
        f2s.append(
            (
                abs(shape["largest_cascade_share"] - observed["largest_cascade_share"])
                + abs(shape["reply_share"] - observed["reply_share"])
                + abs(shape["cascade_depth"] - observed["cascade_depth"]) / 10.0
            )
            / 3.0
        )
        negs.append(shares[0])
    return statistics.fmean(f1s), statistics.fmean(f2s), {"negative_share": statistics.fmean(negs)}


_CTX: dict = {}


def _init(ctx):
    _CTX.update(ctx)


def _evaluate(x, split="search"):
    """Objectives over the search campaigns (or the inner validation one)."""
    library = _CTX["library"]
    params, kol = decode(x, library)
    f1, f2 = [], []
    for profile in _CTX[split]:
        a, b, _ = score(profile, _CTX["observed"][profile.name], params, _CTX["population"],
                        _CTX["seeds"], library, kol)
        f1.append(a)
        f2.append(b)
    combine = max if _CTX["aggregate"] == "worst" else statistics.fmean
    return combine(f1), combine(f2)


def _evaluate_val(x):
    return _evaluate(x, "val")


class Calibration(Problem):
    def __init__(self, pool, genes):
        super().__init__(n_var=len(genes), n_obj=2, xl=np.array([g[1] for g in genes]),
                         xu=np.array([g[2] for g in genes]))
        self.pool = pool

    def _evaluate(self, X, out, *args, **kwargs):
        out["F"] = np.array(self.pool.map(_evaluate, list(X)))


ALGORITHMS = ("nsga2", "moead", "smsemoa", "random")


class Archive(Callback):
    """Every generation's non-dominated set, for inner-validation selection."""

    def __init__(self):
        super().__init__()
        self.X, self.F = [], []

    def notify(self, algorithm):
        self.X.append(algorithm.opt.get("X"))
        self.F.append(algorithm.opt.get("F"))


def optimize(problem: Calibration, args) -> tuple[np.ndarray, np.ndarray, int]:
    """Candidate set, its search objectives and evaluation count; every algorithm
    gets pop_size * generations evaluations. Without --inner-val the candidates are
    the final front; with it, the union of every generation's front."""
    budget = args.pop_size * args.generations
    if args.algorithm == "random":
        rng = np.random.default_rng(args.run_seed)
        X = rng.uniform(problem.xl, problem.xu, size=(budget, problem.n_var))
        out: dict = {}
        problem._evaluate(X, out)
        front = NonDominatedSorting().do(out["F"], only_non_dominated_front=True)
        return X[front], out["F"][front], budget
    if args.algorithm == "moead":
        ref_dirs = get_reference_directions("uniform", 2, n_partitions=args.pop_size - 1)
        algorithm = MOEAD(ref_dirs, n_neighbors=15, prob_neighbor_mating=0.7)
    elif args.algorithm == "smsemoa":
        algorithm = SMSEMOA(pop_size=args.pop_size)
    else:
        algorithm = NSGA2(pop_size=args.pop_size)
    archive = Archive() if args.inner_val else None
    result = minimize(problem, algorithm, ("n_eval", budget), seed=args.run_seed, verbose=False,
                      **({"callback": archive} if archive else {}))
    X, F = np.atleast_2d(result.X), np.atleast_2d(result.F)
    if archive:
        X, unique = np.unique(np.vstack(archive.X), axis=0, return_index=True)
        F = np.vstack(archive.F)[unique]
    return X, F, int(result.algorithm.evaluator.n_eval)


def selection_score(solution: dict) -> float:
    """How a single solution is picked from a returned front: validation if any, else training."""
    if "val_f1" in solution:
        return solution["val_f1"] + solution["val_f2"]
    return solution["train_f1"] + solution["train_f2"]


def hand_set(train) -> pilot.SimParams:
    """The paper's coefficients with a prior averaged over training campaigns only."""
    prior = tuple(statistics.fmean(p.target_distribution[i] for p in train) for i in range(3))
    return pilot.SimParams(baseline_prior=prior)


def run_fold(campaigns, observed, held_out, args, library) -> dict:
    train = [p for p in campaigns if p.name != held_out.name]
    # Inner validation: one training campaign, rotated by run seed, is kept out of
    # the search and used only to choose which candidates to return.
    val = [train[(args.run_seed - 1) % len(train)]] if args.inner_val else []
    search = [p for p in train if p not in val]
    genes = gene_list(library)
    ctx = {"search": search, "val": val, "observed": observed, "population": args.population,
           "seeds": list(range(args.seeds)), "library": library, "aggregate": args.aggregate}
    started = time.time()
    with Pool(args.workers, initializer=_init, initargs=(ctx,)) as pool:
        X, F, evaluations = optimize(Calibration(pool, genes), args)
        V = np.array(pool.map(_evaluate_val, list(X))) if val else None
    val_evaluations = len(X) if val else 0
    if val:
        keep = NonDominatedSorting().do(V, only_non_dominated_front=True)
        X, F, V = X[keep], F[keep], V[keep]
    test_seeds = list(range(1000, 1000 + args.test_seeds))

    def test(params, kol=None):
        f1, f2, extra = score(held_out, observed[held_out.name], params, args.population,
                              test_seeds, library, kol)
        return {"f1": f1, "f2": f2, **extra}

    pareto = []
    for i, (x, f) in enumerate(zip(X, F)):
        params, kol = decode(x, library)
        solution = {"genes": dict(zip((g[0] for g in genes), map(float, x))), "kol": kol,
                    "train_f1": float(f[0]), "train_f2": float(f[1]), "test": test(params, kol)}
        if val:
            solution.update(val_f1=float(V[i][0]), val_f2=float(V[i][1]))
        pareto.append(solution)
    return {
        "held_out": held_out.name,
        "seconds": round(time.time() - started, 1),
        "algorithm": args.algorithm,
        "aggregate": args.aggregate,
        "inner_val": val[0].name if val else None,
        "evaluations": evaluations,
        "val_evaluations": val_evaluations,
        "baseline_hand_set": test(hand_set(train)),
        "baseline_original_leaky": test(pilot.SimParams()),
        "observed": observed[held_out.name],
        "authentic_negative_share": held_out.negative,
        "pareto": pareto,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--population", type=int, default=500)
    parser.add_argument("--seeds", type=int, default=3, help="seeds per evaluation")
    parser.add_argument("--test-seeds", type=int, default=10)
    parser.add_argument("--pop-size", type=int, default=40)
    parser.add_argument("--generations", type=int, default=30)
    parser.add_argument("--algorithm", choices=ALGORITHMS, default="nsga2")
    parser.add_argument("--aggregate", choices=("mean", "worst"), default="mean",
                        help="combine per-campaign objectives by mean or by worst case")
    parser.add_argument("--inner-val", action="store_true",
                        help="hold one training campaign out of the search to select the front")
    parser.add_argument("--run-seed", type=int, default=1)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--folds", nargs="*", help="held-out campaign names (default: all)")
    parser.add_argument("--library", type=Path, nargs="*", default=[],
                        help="KOL reaction library JSONL files; omit for public tier only")
    parser.add_argument("--tag", default="pilot", help="output file prefix")
    parser.add_argument("--output", type=Path, default=Path(__file__).parent / "results")
    args = parser.parse_args()

    campaigns = pilot.load_campaigns(
        DATA / "apify" / "data" / "campaign_sentiment_summary_full.csv",
        DATA / "apify" / "data" / "social_comments_crawled.jsonl",
    )
    observed = observed_shapes()
    library = load_library(args.library) if args.library else None
    args.output.mkdir(parents=True, exist_ok=True)
    out_path = args.output / f"{args.tag}_{args.algorithm}_run{args.run_seed}.jsonl"
    with out_path.open("w", encoding="utf-8") as handle:
        for held_out in campaigns:
            if args.folds and held_out.name not in args.folds:
                continue
            fold = run_fold(campaigns, observed, held_out, args, library)
            handle.write(json.dumps(fold, ensure_ascii=False) + "\n")
            handle.flush()
            # Chosen on training objectives only; the held-out scores are just reported.
            pick = min(fold["pareto"], key=selection_score)
            print(f"{held_out.name}: {fold['evaluations']} evals in {fold['seconds']}s | "
                  f"hand-set f1={fold['baseline_hand_set']['f1']:.3f} f2={fold['baseline_hand_set']['f2']:.3f} | "
                  f"picked f1={pick['test']['f1']:.3f} f2={pick['test']['f2']:.3f}", flush=True)
    print(f"wrote {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
