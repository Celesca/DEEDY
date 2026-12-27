# DEEDY

**Digital Environment for Emergent Dynamics and Yield**: a Thai-centric hybrid agent-based simulator for social-media campaigns, with a leakage-resistant way to check simulated reactions against real ones.

DEEDY builds a simulated audience from a campaign's facts, lets LLM-driven key opinion leaders (KOLs) and a larger stochastic public react to it, and then scores the synthetic discourse against authentic Thai comments that the agents never saw. It is a tool for exploring scenarios and finding failure modes. It does not forecast consumer behavior.

> **Status (2026-12-14):** DEEDY is being remade as a GECCO 2027 paper on evolutionary multi-objective calibration, with a new English Bluesky dataset. See [`docs/`](docs/) for the current state. The rest of this README describes the earlier ISAI-NLP paper.

The key design choice is the **evidence split**. Each campaign's evidence is divided into scenario facts (`S`), which build the simulation, and authentic reactions (`G`), which are held out for scoring. Comments, their summaries, and sentiment proportions from `G` are never put into an agent prompt, so the simulator can't repeat the answers it is graded on.

## What the paper found

The evaluation covers five Thai campaigns (Parameter Gelato, KFC Bucket Ware, MK Buffet, Walk/Run for Glasses by Top Charoen, and Thai Chuai Thai Plus) with 4,985 unique comments from 33 posts.

- **Experiments 1–5** made 1,300 OpenRouter generation calls (DeepSeek V4 Flash and Qwen3.5 Flash; Qwen3.5 Flash replaced Qwen3 8B after OpenRouter retired it). They varied grounding, Thai-context prompting, the response model, feed and network assumptions, and message clarity. No paired contrast excludes zero under a campaign-clustered 95% CI; with five campaigns, effects smaller than about 0.03–0.05 JSD can't be resolved. Every agent configuration under-produced negative reactions (at most 7% against 9–46% in the authentic comments). Seed reliability is moderate to good (ICC 0.49–0.88).
- **Blinded judge**: GLM-5.3-Flash judged 800 real–synthetic pairs twice each, with the A/B order reversed the second time. It picked the synthetic reaction as authentic in 68.3% of judgments (realism 0.684, campaign-clustered 95% CI 0.590–0.740) and rated it higher on every quality dimension. The judge rewards polish, so its scores are not evidence of realism.
- **Observed reply trees** (recrawled from 32 Facebook and TikTok posts) are flat: the largest thread holds 1–8% of a post's comments, whereas simulated cascades hold 11–42%.
- **Bottom line**: DEEDY gives an auditable workflow and a useful sensitivity analysis. It does not show behavioral fidelity, campaign effectiveness, or forecasting ability.

## Repository layout

| Path | Contents |
|---|---|
| [`1_data-prep/`](1_data-prep/) | Comment collection (Crawl4AI, Bluesky, Apify) and sentiment labeling |
| [`MiroFish_App/`](MiroFish_App/) | **The current application**: backend, frontend, and the paper experiments in [`experiments/`](MiroFish_App/experiments/) |
| [`MiroFish_App/result_rerun/`](MiroFish_App/result_rerun/) | **Outputs reported in the paper**: Experiments 1–5 and the judge with Qwen3.5 Flash and the full-corpus reference, plus contrasts and reliability |
| [`MiroFish_App/result_fullref/`](MiroFish_App/result_fullref/) | Non-generative sweep (Table V) and reply-tree comparison, seeded from the full-corpus reference |
| [`MiroFish_App/result/`](MiroFish_App/result/) | The first (31 August) version's outputs (Qwen3 8B, 80-comment reference), kept for comparison |
| [`2_mirofish/`](2_mirofish/) | Earlier MiroFish fork with an architecture guide and the first DEEDY Thai core |
| [`paper_plan/paper/`](paper_plan/paper/) | Paper sources. The current version is `25-10-2026.tex` with `supplementary.tex`; `31-8-2026.tex` is the first version |
| [`docs/`](docs/) | Current documentation: project overview, the Bluesky dataset, labeling, and the archived Thai dataset |

DEEDY adapts [MiroFish](https://mirofish.homes/blog/mirofish-project), which turns seed documents into a GraphRAG-grounded world and runs [OASIS](https://github.com/camel-ai/oasis) social interactions. The scored experiments call the generator models directly with a fixed scenario packet. They don't use the full GraphRAG/OASIS runtime, which serves the interactive application.

## Setup

All LLM calls go through [OpenRouter](https://openrouter.ai/), so one key is enough:

```sh
cp .env.example .env      # one file at the repo root; set OPENROUTER_API_KEY
pip install -r MiroFish_App/backend/requirements.txt
```

`OPENROUTER_API_KEY` is read first. `LLM_API_KEY` and `OPENAI_API_KEY` are fallbacks. Graph features of the interactive app also need `ZEP_API_KEY`; the paper experiments don't.

## Reproducing the experiments

Run these from the repository root. Each runner supports `--dry-run`, which prints the call plan and a cost estimate without sending any requests, and `--smoke-test`. Each runner resumes interrupted runs.

```sh
# Experiments 1–3: grounding, Thai prompting, response model
python3 MiroFish_App/experiments/run_llm_exp123.py \
  --summary 1_data-prep/apify/data/campaign_sentiment_summary_full.csv \
  --threads 1_data-prep/apify/data/social_comments_crawled.jsonl \
  --analysis 1_data-prep/apify/data/campaign_sentiment_analysis.jsonl \
  --output MiroFish_App/result_rerun

# Experiments 4–5: feed/network sensitivity and message clarity
python3 MiroFish_App/experiments/run_llm_exp45.py \
  --scenarios MiroFish_App/experiments/exp45_scenarios.json \
  --summary 1_data-prep/apify/data/campaign_sentiment_summary_full.csv \
  --output MiroFish_App/result_rerun

# Blinded real-vs-synthetic judge
python3 MiroFish_App/experiments/run_llm_judge_exp45.py \
  --synthetic MiroFish_App/result_rerun/llm_exp45_calls.jsonl \
  --real-comments 1_data-prep/apify/data/social_comments_crawled.jsonl \
  --analysis 1_data-prep/apify/data/campaign_sentiment_analysis.jsonl \
  --summary 1_data-prep/apify/data/campaign_sentiment_summary_full.csv \
  --scenarios MiroFish_App/experiments/exp45_scenarios.json \
  --output MiroFish_App/result_rerun
```

Docker equivalents (`docker compose --profile experiments run --rm llm-experiments`, and so on) are listed in [`MiroFish_App/experiments/README.md`](MiroFish_App/experiments/README.md).

### Analyses that need no API key

These scripts read stored outputs and write CSVs next to them. Run them from `MiroFish_App/`, adding `--results result_rerun` to reproduce the paper (`label_agreement` and `dump_prompts` already read it):

| Command | Produces |
|---|---|
| `python -m experiments.paired_contrast_ci` | Paired JSD contrasts (Table VI): run-to-run spread and a cluster-bootstrap CI of the mean |
| `python -m experiments.judge_cluster_ci` | Judge metrics with pair-, campaign–seed-, and campaign-clustered CIs |
| `python -m experiments.seed_reliability` | How well campaign-level JSD reproduces across seeds (ICC) |
| `python -m experiments.label_agreement` | Agreement (Cohen's kappa) between the judge's and the reference's sentiment labels |
| `python -m experiments.dump_prompts` | Rebuilds every prompt, checks it against the logged hash, and writes them to `--out` (default `docs/prompts.md`) |

Add `--summary <csv>` to `paired_contrast_ci` to rescore every run against a different sentiment reference without calling a model again.

### Sentiment reference

The paper's reference labels every unique comment with `openai/gpt-6-luna-decisions` through the OpenRouter Decisions API. The labels are deterministic, and the labeler comes from neither generator's model family:

```sh
python 1_data-prep/labeling/label_all_comments.py     # resumable; writes campaign_sentiment_summary_full.csv
```

To regenerate every reference-dependent number in the paper without calling a model, first rerun the non-generative sweep, because its population is seeded from the reference:

```sh
cd MiroFish_App
python experiments/run_paper_pilot.py --summary ../1_data-prep/apify/data/campaign_sentiment_summary_full.csv \
  --threads ../1_data-prep/apify/data/social_comments_crawled.jsonl --output result_fullref
python -m experiments.rescore_reference --summary ../1_data-prep/apify/data/campaign_sentiment_summary_full.csv --sweep result_fullref
python -m experiments.paired_contrast_ci --summary ../1_data-prep/apify/data/campaign_sentiment_summary_full.csv --out result_fullref/paired_contrast_ci.csv
```

The first version's reference, an ensemble that labeled only the first 80 comments per campaign ([`llm_prelabel.py`](1_data-prep/labeling/llm_prelabel.py)), is kept in `campaign_sentiment_summary.csv` for sensitivity checks.

## Limitations

- The campaigns are a convenience sample of public posts, not a representative sample of Thai consumers.
- Observed reply trees are much flatter than the simulated cascades, so network results are sensitivity bounds, not validated cascades.
- Sentiment labels come from LLMs. Native-Thai human evaluation is still pending.
- The study uses a single LLM judge, and that judge shows measurable position bias.

## Citation

> DEEDY: Thai-Centric Hybrid Agent-Based Simulation and Leakage-Resistant Evaluation of Social-Media Campaigns. 2026.

Please cite the paper, and the projects it builds on:

- **MiroFish**: [project overview](https://mirofish.homes/blog/mirofish-project) · [GitHub](https://github.com/666ghj/MiroFish)
- **OASIS**: Yang et al., *OASIS: Open Agent Social Interaction Simulations with One Million Agents* · [arXiv:2411.11581](https://arxiv.org/abs/2411.11581) · [GitHub](https://github.com/camel-ai/oasis)
