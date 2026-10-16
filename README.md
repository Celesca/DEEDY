# DEEDY

**Digital Environment for Emergent Dynamics and Yield**: a Thai-centric hybrid agent-based simulator for social-media campaigns, with a leakage-resistant way to check simulated reactions against real ones.

DEEDY builds a simulated audience from a campaign's facts, lets LLM-driven key opinion leaders (KOLs) and a larger stochastic public react to it, and then scores the synthetic discourse against authentic Thai comments that the agents never saw. It is a tool for exploring scenarios and finding failure modes. It does not forecast consumer behavior.

![DEEDY pipeline: crawl, evidence split, scenario packet, KOL and public tiers, synthetic trace, held-out evaluation](docs/deedy-pipeline.svg)

The key design choice is the **evidence split**. Each campaign's evidence is divided into scenario facts (`S`), which build the simulation, and authentic reactions (`G`), which are held out for scoring. Comments, their summaries, and sentiment proportions from `G` are never put into an agent prompt, so the simulator can't repeat the answers it is graded on.

## What the paper found

The evaluation covers five Thai campaigns (Parameter Gelato, KFC Bucket Ware, MK Buffet, Walk/Run for Glasses by Top Charoen, and Thai Chuai Thai Plus) with 5,000 comments from 33 posts.

- **Experiments 1–5** made 1,300 OpenRouter generation calls (DeepSeek V4 Flash and Qwen3 8B). They varied grounding, Thai-context prompting, the response model, feed and network assumptions, and message clarity. No contrast had a confidence interval for the mean that excluded zero. With five campaigns, these experiments can't detect effects smaller than about 0.02–0.10 JSD.
- **Blinded judge**: GLM-5.3-Flash judged 741 real–synthetic pairs twice each, with the A/B order reversed the second time. It picked the authentic comment in 59.3% of judgments, so the synthetic-realism score was 0.406 (95% CI 0.374–0.438). It still rated the synthetic reactions as more natural and more relevant to the campaign. In short, the simulated comments are too polished.
- **Bottom line**: DEEDY gives an auditable workflow and a useful sensitivity analysis. It does not show behavioral fidelity, campaign effectiveness, or forecasting ability.

## Repository layout

| Path | Contents |
|---|---|
| [`1_data-prep/`](1_data-prep/) | Comment collection (Apify, crawl4ai), cleaning, and sentiment labeling |
| [`MiroFish_App/`](MiroFish_App/) | **The current application**: backend, frontend, and the paper experiments in [`experiments/`](MiroFish_App/experiments/), with outputs in [`result/`](MiroFish_App/result/) |
| [`2_mirofish/`](2_mirofish/) | Earlier MiroFish fork with an architecture guide and the first DEEDY Thai core |
| [`paper_plan/paper/`](paper_plan/paper/) | Paper sources. The camera-ready version is `31-8-2026.tex`, plus `supplementary.tex` |
| [`docs/`](docs/) | The pipeline diagram above (HTML source and SVG) |

DEEDY adapts [MiroFish](https://mirofish.homes/blog/mirofish-project), which turns seed documents into a GraphRAG-grounded world and runs [OASIS](https://github.com/camel-ai/oasis) social interactions. The scored experiments call the generator models directly with a fixed scenario packet. They don't use the full GraphRAG/OASIS runtime, which serves the interactive application.

## Setup

All LLM calls go through [OpenRouter](https://openrouter.ai/), so one key is enough:

```sh
cp MiroFish_App/.env.example MiroFish_App/.env   # then set OPENROUTER_API_KEY
pip install -r MiroFish_App/backend/requirements.txt
```

`OPENROUTER_API_KEY` is read first. `LLM_API_KEY` and `OPENAI_API_KEY` are fallbacks. Graph features of the interactive app also need `ZEP_API_KEY`; the paper experiments don't.

## Reproducing the experiments

Run these from the repository root. Each runner supports `--dry-run`, which prints the call plan and a cost estimate without sending any requests, and `--smoke-test`. Each runner resumes interrupted runs.

```sh
# Experiments 1–3: grounding, Thai prompting, response model
python3 MiroFish_App/experiments/run_llm_exp123.py \
  --summary 1_data-prep/apify/data/campaign_sentiment_summary.csv \
  --threads 1_data-prep/apify/data/social_comments_crawled.jsonl \
  --analysis 1_data-prep/apify/data/campaign_sentiment_analysis.jsonl \
  --output MiroFish_App/result

# Experiments 4–5: feed/network sensitivity and message clarity
python3 MiroFish_App/experiments/run_llm_exp45.py \
  --scenarios MiroFish_App/experiments/exp45_scenarios.json \
  --summary 1_data-prep/apify/data/campaign_sentiment_summary.csv \
  --output MiroFish_App/result

# Blinded real-vs-synthetic judge
python3 MiroFish_App/experiments/run_llm_judge_exp45.py \
  --synthetic MiroFish_App/result/llm_exp45_calls.jsonl \
  --real-comments 1_data-prep/apify/data/social_comments_crawled.jsonl \
  --analysis 1_data-prep/apify/data/campaign_sentiment_analysis.jsonl \
  --summary 1_data-prep/apify/data/campaign_sentiment_summary.csv \
  --scenarios MiroFish_App/experiments/exp45_scenarios.json \
  --output MiroFish_App/result
```

Docker equivalents (`docker compose --profile experiments run --rm llm-experiments`, and so on) are listed in [`MiroFish_App/experiments/README.md`](MiroFish_App/experiments/README.md).

### Analyses that need no API key

These scripts read the stored outputs in `MiroFish_App/result/` and write CSVs next to them. Run them from `MiroFish_App/`:

| Command | Produces |
|---|---|
| `python -m experiments.paired_contrast_ci` | Paired JSD contrasts (Table VI): run-to-run spread and a cluster-bootstrap CI of the mean |
| `python -m experiments.judge_cluster_ci` | Judge metrics with pair-, campaign–seed-, and campaign-clustered CIs |
| `python -m experiments.seed_reliability` | How well campaign-level JSD reproduces across seeds (ICC) |

Add `--summary <csv>` to `paired_contrast_ci` to rescore every run against a different sentiment reference without calling a model again.

### Sentiment reference

The reference distribution used in the paper comes from an LLM ensemble that labeled the first 80 comments of each campaign; the counts were then rescaled ([`llm_prelabel.py`](1_data-prep/apify/llm_prelabel.py)). To label all 5,000 comments one at a time instead:

```sh
python 1_data-prep/apify/label_all_comments.py --model z-ai/glm-5.3-flash
```

This writes `campaign_sentiment_summary_full.csv`, which works directly as the `--summary` input above. Use a labeler from a different model family than the generators so the labels aren't biased toward their own outputs.

## Limitations

- The campaigns are a convenience sample of public posts, not a representative sample of Thai consumers.
- The crawl has no reply links. Network results are therefore model sensitivity analyses, not validated cascades.
- Sentiment labels come from LLMs. Native-Thai human evaluation is still pending.
- The study uses a single LLM judge, and that judge shows measurable position bias.

## Citation

> DEEDY: Thai-Centric Hybrid Agent-Based Simulation and Leakage-Resistant Evaluation of Social-Media Campaigns. 2026.

Please cite the paper, and the projects it builds on:

- **MiroFish**: [project overview](https://mirofish.homes/blog/mirofish-project) · [GitHub](https://github.com/666ghj/MiroFish)
- **OASIS**: Yang et al., *OASIS: Open Agent Social Interaction Simulations with One Million Agents* · [arXiv:2411.11581](https://arxiv.org/abs/2411.11581) · [GitHub](https://github.com/camel-ai/oasis)
