# Project overview

## Direction

DEEDY simulates how an online audience reacts to a campaign or news event. Its simulator is agent based: LLM-driven key opinion leaders (the KOL tier) seed reactions, and a larger stochastic public spreads them through reply cascades.

The GECCO 2027 paper treats the simulator's parameters as a search problem. Evolutionary multi-objective algorithms tune them so that simulated discourse matches real discourse, and the tuned simulator is scored on topics it never saw during the search.

- **Objectives** (minimized):
  - f1: distance between simulated and real sentiment shares. This is the square root of the Jensen–Shannon divergence.
  - f2: error in cascade shape against the observed reply trees.
- **Algorithms:** NSGA-II, MOEA/D, SMS-EMOA, with random search as a baseline.
- **Generalization:** leave-one-topic-out folds. Results report hypervolume on training and test folds, and overfitting as defined by Read et al. 2016.
- **Simulator:** the same agent concept as before, lightly adjusted. The development team owns the simulator and the paper; this documentation covers data and calibration.

## Pipeline

1. **Collect.** `1_data-prep/bluesky/bluesky_crawl.py` gathers English posts, reply trees, quotes, reposts and profiles for each topic. See [dataset-bluesky.md](dataset-bluesky.md).
2. **Label.** `1_data-prep/labeling/label_all_comments.py --source bluesky` labels every post's sentiment toward the topic's target. See [labeling.md](labeling.md).
3. **Calibrate.** `3_evo-calibration/calibrate.py` runs the multi-objective search over leave-one-topic-out folds. `analyze.py` and `plot_fronts.py` summarize the runs.
4. **Simulate.** `MiroFish_App/experiments/run_paper_pilot.py` is the public-tier engine that `calibrate.py` drives. Its `SimParams` defaults reproduce the earlier paper's runs.

## Repository map

| Path | Contents |
|---|---|
| `1_data-prep/topics/` | Topic lists, one file per crawl |
| `1_data-prep/data/` | Output of every crawler and of the labeler. Gitignored |
| `1_data-prep/labeling/` | The sentiment labeler (`label_all_comments.py`), label comparison (`compare_labels.py`) and the human-labeling tools |
| `1_data-prep/bluesky/` | The Bluesky crawler and its tests |
| `1_data-prep/apify/` | The archived Thai data, and the crawler that uses paid Apify Actors |
| `1_data-prep/crawl4ai-comments-query/` | The Facebook and TikTok crawler, and the archived Thai reply trees |
| `3_evo-calibration/` | Calibration code, the KOL reaction library, and the results on the Thai data |
| `MiroFish_App/` | The simulator, the interactive app, and the earlier paper's experiments |
| `paper_plan/` | Paper sources and literature notes |

## Status

**Done:**
- Calibration pipeline built and run on the Thai data: 4 conditions × 4 algorithms × 30 runs × 5 folds. See [dataset-thai-archive.md](dataset-thai-archive.md).
- Bluesky crawl of all 20 topics completed on 2026-12-14: 62,229 posts, 77,224 reposts, 78,705 distinct accounts.
- Labeler extended to read Bluesky posts. Not yet run.

**Open:**
- Labeling decisions, listed in [labeling.md](labeling.md#decisions-needed). The main ones are the sentiment target for six topics and how to treat posts without text and quote posts.
- Full labeling run and a human-label agreement check.
- Porting `calibrate.py` and the reply-tree metric from the Thai files to the Bluesky files. f2 can use reply trees, quote cascades or repost counts; the crawl keeps all three.
- Rerunning the calibration grid on the 20 Bluesky topics.
