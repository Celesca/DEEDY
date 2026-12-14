# Archive: Thai campaign dataset

The first versions of DEEDY used Thai social-media comments on five marketing campaigns. This dataset is kept for reference. New work uses the [Bluesky dataset](dataset-bluesky.md).

## Contents

| Item | Value |
|---|---|
| Campaigns | Parameter Gelato, KFC Bucket Ware, MK Buffet, Walk/Run for Glasses (Top Charoen), Thai Chuai Thai Plus |
| Comments | 4,985 unique comments from 33 Facebook, TikTok and Instagram posts |
| Reply trees | Recrawled from 32 Facebook and TikTok posts |
| Sentiment labels | Every comment, labeled by `openai/gpt-6-luna-decisions` (positive / neutral / negative) |

Where it lives:

- `1_data-prep/apify/data/`: the crawled comments (`social_comments_crawled.jsonl`), the labels (`comment_sentiment_labels.jsonl`) and the per-campaign shares (`campaign_sentiment_summary_full.csv`).
- `1_data-prep/crawl4ai-comments-query/output/replies/`: the reply trees.
- The crawlers next to them (Apify actors, and the browser-based Facebook and TikTok collectors) are no longer maintained.

## Calibration results on this dataset

`3_evo-calibration/` ran the full grid on these five campaigns: 4 conditions × 4 algorithms × 30 runs × 5 leave-one-campaign-out folds, with 5,000 evaluations per fold. Full tables are in [`3_evo-calibration/results/summary.md`](../3_evo-calibration/results/summary.md). The figures are in `3_evo-calibration/results/figures/`.

- **Without validation, the evolutionary algorithms overfit.**
  - They win on training hypervolume. NSGA-II has an overfittedness of 0.82.
  - Random search wins on held-out hypervolume: 0.747 against 0.672 for NSGA-II.
- **Inner validation fixes most of this.** One training campaign is held out to select the front.
  - Overfittedness falls to about 0.47.
  - NSGA-II's test hypervolume rises to 0.700.
  - Random search no longer beats the evolutionary algorithms.
- **Worst-case aggregation across training campaigns** gives small test gains. It does not reduce overfitting.
- **The KOL reaction library adds nothing measurable.** LLM panels barely separate campaigns: their negative share spans 0.04–0.08 across campaigns, against 0.37 in the real comments.
- **Cascade shape (f2) improves strongly over the hand-set parameters.** Sentiment (f1) is bounded by how far each campaign sits from the shared prior.

Five campaigns are too few for firm conclusions. That is the main reason for collecting 20 topics on Bluesky.

## The earlier paper

The ISAI-NLP version of the paper evaluated LLM agents on this dataset. Its sources are in `paper_plan/paper/`, its outputs in `MiroFish_App/result_rerun/`, and its documentation in the git history of `docs/` before 2026-12-14.
