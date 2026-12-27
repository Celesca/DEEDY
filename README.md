# DEEDY

DEEDY is an agent-based simulator for social-media discussions. The current GECCO study asks whether an evolved router can use a fixed number of LLM calls to better reproduce who comments, who replies, and how conversations unfold. Messages enter the shared timeline after publication and can change what later agents see.

The study compares genetic, random, and coordinate search under the same evaluation budget. It also compares the resulting policy with uniform, fixed-cohort, and entropy-based routing. The pipeline has run end to end on synthetic X and Facebook traces. The empirical study requires approved English-language traces and validation of the reaction codebook.

[GECCO paper draft](3_gecco/draft_paper.tex) · [Research notes](3_gecco/research_notes.md) · [Experiment guide](3_gecco/README.md)

## Try the pipeline

Run from the repository root with Python 3.10 or later. These commands use the standard library and run offline.

```sh
python3 -m unittest discover -s 3_gecco/tests
python3 3_gecco/run.py audit 3_gecco/fixtures/synthetic.json
python3 3_gecco/run.py study 3_gecco/fixtures/synthetic.json \
  --output 3_gecco/runs/offline-study --slots 8 --calls 0
```

Each run creates a new output directory with a JSON report and SQLite trace. Studies also save the selected policies before holdout scoring. Use a new output path to rerun a command.

## Run a live pilot

Set `OPENROUTER_API_KEY` in the repository root's `.env`. Add it to the existing file if you already have one. The default is a pinned GPT‑4.1 Mini model on OpenRouter. This example compares a zero-call ABM with uniform routing and makes one live call.

```sh
python3 3_gecco/run.py pilot 3_gecco/fixtures/synthetic.json \
  --output 3_gecco/runs/live-pilot --slots 8 --budgets 0,1 --one-trace
```

Add `--plan` to preview the number of calls and estimated cost. The [experiment guide](3_gecco/README.md#prepare-an-empirical-study) covers trace eligibility, repeated evaluations of fixed routers, blinded human coding, and the holdout protocol.

## Repository layout

| Path | Purpose |
| --- | --- |
| [`3_gecco/`](3_gecco/) | GECCO paper, research notes, CLI, synthetic fixture, and tests |
| [`backend/`](backend/) | Trace adapters, simulation, OpenRouter client, optimization, metrics, and replay |
| [`1_data-prep/`](1_data-prep/) | Crawlers for Facebook, TikTok and Bluesky, and sentiment labeling |
| [`archive/`](archive/) | Part 1 documentation, the original data-preparation pipeline, and the earlier MiroFish fork |
| [`MiroFish_App/`](MiroFish_App/) | Part 1 application, Thai campaign experiments, and their outputs |
| [`docs/part1/`](docs/part1/) | Part 1 paper and supporting material |

The [archived README](archive/README.md) documents the Thai campaign study and links to its results and reproduction commands.
