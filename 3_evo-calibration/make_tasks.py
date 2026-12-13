#!/usr/bin/env python3
"""Write the experiment grid as a task file: one calibrate.py command per line, for any job runner.

The main grid crosses every algorithm with two genomes, public tier only
("base") and public tier plus the KOL library ("kol"), over 30 run seeds. The
overfitting grid adds two public-tier variants: worst-case aggregation over the
training campaigns ("worst") and inner-validation selection ("ival").
Every run gets the same budget of pop_size * generations evaluations per fold.
Runs whose result file already holds all five folds are left out, so writing
the file again after a partial job lists only what is missing.
"""

from __future__ import annotations

import argparse
from pathlib import Path

HERE = Path(__file__).parent
LIBRARY = ["3_evo-calibration/library/output/library_qwen3.5-9b.jsonl",
           "3_evo-calibration/library/output/library_typhoon2.5-4b.jsonl"]
CONDITIONS = {
    "base": [],
    "kol": ["--library", *LIBRARY],
    # overfitting-aware variants of the public-tier genome
    "worst": ["--aggregate", "worst"],
    "ival": ["--inner-val"],
}
ALGORITHMS = ("nsga2", "moead", "smsemoa", "random")
FOLDS = 5


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runs", type=int, default=30)
    parser.add_argument("--pop-size", type=int, default=50)
    parser.add_argument("--generations", type=int, default=100)
    parser.add_argument("--algorithms", nargs="+", choices=ALGORITHMS, default=list(ALGORITHMS))
    parser.add_argument("--conditions", nargs="+", choices=list(CONDITIONS), default=["base", "kol"])
    parser.add_argument("--output", type=Path, default=HERE / "tasks" / "main.txt")
    args = parser.parse_args()

    lines = []
    for run in range(1, args.runs + 1):
        for condition in args.conditions:
            for algorithm in args.algorithms:
                result = HERE / "results" / f"{condition}_{algorithm}_run{run}.jsonl"
                if result.exists() and len(result.read_text(encoding="utf-8").splitlines()) == FOLDS:
                    continue
                lines.append(" ".join([
                    "--algorithm", algorithm, "--run-seed", str(run), "--tag", condition,
                    "--pop-size", str(args.pop_size), "--generations", str(args.generations),
                    *CONDITIONS[condition],
                ]))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(lines)} runs -> {args.output}")


if __name__ == "__main__":
    main()
