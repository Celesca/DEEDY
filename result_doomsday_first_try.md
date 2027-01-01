# Avengers Doomsday routing pilot

The genetic router did not improve both fidelity measures on the held-out Doomsday discussion. The entropy baseline, selected on the earlier Labubu discussion, had lower cohort and system loss at the same two-call budget. The genetic router saved both calls for the final two slots of each zero-shot rollout. All four allocations were forced by the quota, so the experiment provides no evidence that the router detected a useful time to call the LLM in that condition.

## What the method is called

The GECCO paper calls the method **evolutionary budgeted routing**. Mathematically, it is a **budget-constrained sequential decision policy**. At slot $t$, the router chooses whether the active simulated agent $i$ uses the shared LLM or the stochastic agent-based model (ABM). The genetic algorithm learns the router's parameters on development trajectories. During simulation the router makes one decision at a time from the current feed and the remaining budget. The LLM can pass, comment on a seed post, or reply to a visible message. Its action can change later agents' feeds. [GECCO draft, Methodology and Experiments](3_gecco/draft_paper.tex)

The router's score is

$$
s_\theta(i,t)=\alpha_{g_i}+\beta^\top x_{it}+\gamma_{g_i}H_{it}.
$$

Here $g_i$ is the agent's prior-activity cohort, $x_{it}$ contains the visible reply count, thread age, and time since the agent last acted, and $H_{it}$ is the normalized entropy of the ABM's action probabilities. For $0<K_t<N_t$, the router calls the LLM if $s_\theta(i,t)>\tau+2(K/N-K_t/N_t)$, where $K_t$ and $N_t$ are the remaining call and slot counts. It uses the ABM when $K_t=0$ and calls the LLM when $K_t=N_t$. Thus each rollout makes exactly $K$ allocations. The router learns when to invoke the same checkpoint throughout the experiment. Its timing inputs describe the current discussion, and it has no direct clock-hour coefficient.

The genetic, random, and coordinate optimizers all minimize $F(\theta)=(\overline L_{\mathrm{group}}+\overline L_{\mathrm{system}})/2$. Group loss is the mean author-weighted Jensen–Shannon divergence (JSD) for action type × reaction across eligible cohorts. System loss averages subtree size/depth JSD and Wasserstein-1 distance between hourly reply distributions, scaled by 23 hours. Lower is better on both endpoints.

## Data and protocol

The export contains 43,730 records across 20 topics. The Doomsday slice has 2,068 rows, comprising four seed posts and 2,064 user messages. I treated the four threads as one event and set its anchor to the last supplied Marvel post so all four seeds were already visible. The two 24-hour windows start at 17:11:09 UTC on December 19 and 20, 2026. This covers the opening-weekend discussion. [Labeled X export](data/deedy_x_replies_labeled_2026-12-31.csv)

| Split | X discussion and anchor (UTC) | Seeds | Resolved Day 1 messages | Day 2 comments | Day 2 nested replies |
| --- | --- | ---: | ---: | ---: | ---: |
| Calibration | KPop Demon Hunters, 2026-03-12 17:55:11 | 1 | 397 | 18 | 14 |
| Selection | Labubu movie, 2026-08-07 21:49:07 | 1 | 478 | 14 | 8 |
| Held-out test | Avengers Doomsday, 2026-12-19 17:11:09 | 4 | 427 | 25 | 14 |

I selected earlier movie discussions for development and included seeds from the seven days ending at each anchor. The Doomsday windows had 599 and 59 raw user messages respectively. After applying the English-text and chronological parent filters, 427 and 39 remained. There were 25 unresolved English messages across the two windows. The adapter drops a reply when its parent was excluded, including replies to pre-anchor user messages. Day 2 messages came from two of the four seed threads.

Activity counts came from English user messages in the preceding 30 days of this export. The 32 Doomsday Day 2 authors split into 29 with zero recorded prior posts, two with one or two, and one with three or more. Only the first cohort met the three-author minimum. These cohorts reflect the available export history. The comparison used the paper's lexical support/opposition/question/other codebook on observed and simulated messages. The CSV's positive/neutral/negative/unrelated sentiment labels use a different target and were excluded from scoring. The lexical codebook has no blinded human audit for this run.

I used 48 decision slots per simulated day and two LLM allocations per Day 2 rollout (4.17%). All arms used the same ABM Day 1 warm-up and schedules. Optimizers shared four starting candidates and received six evaluations per search seed, with search seeds 41 and 97 and rollout seeds 17 and 29. Checkpoints were evaluated on Labubu and policies were frozen before Doomsday scoring. The local checkpoint was Qwen3-VL-2B-Instruct (`89644892e4d85e24eaac8bacfd4f463576704203`) with greedy text generation. Identical prompts reused the same local generation, while every routed slot counted against its arm's quota. A development-only preflight exposed invalid reply targets. The measured run clarified the prompt rule that seed responses use the comment action and kept the paper's validation and fallback rules.

## Held-out Doomsday results

Means across the two paired rollout seeds, with synthetic warm-up and ordinary feed visibility. All routed arms made two allocations per rollout. Observed Day 2 had 25 comments and 14 nested replies.

| Policy | Cohort loss ↓ | System loss ↓ | Subtree JSD ↓ | Reply Wasserstein ↓ | Mean comments | Mean replies |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Genetic router | 0.0965 | 0.0973 | 0.0666 | 0.1281 | 19.5 | 13.0 |
| Entropy | 0.0782 | 0.0858 | 0.0664 | 0.1052 | 20.0 | 12.5 |
| Uniform | 0.0701 | 0.1003 | 0.0706 | 0.1300 | 19.0 | 12.5 |
| Fixed cohort | 0.0920 | 0.0795 | 0.0476 | 0.1114 | 19.5 | 12.5 |
| Random search | 0.0965 | 0.0973 | 0.0666 | 0.1281 | 19.5 | 13.0 |
| Coordinate search | 0.0965 | 0.0973 | 0.0666 | 0.1281 | 19.5 | 13.0 |
| Group-only refit | 0.0935 | 0.1044 | 0.0807 | 0.1281 | 19.0 | 13.0 |
| Context-only refit | 0.0965 | 0.0973 | 0.0666 | 0.1281 | 19.5 | 13.0 |
| Zero-call ABM | 0.0904 | 0.0900 | 0.0664 | 0.1136 | 20.0 | 12.5 |

Entropy was the strongest simple baseline on Labubu, with fitness 0.1541 versus 0.1645 for uniform and 0.1667 for fixed cohort. Define gain as baseline loss minus genetic-router loss. On Doomsday, the gains against entropy were **−0.0183 for cohort** and **−0.0115 for system**. The main system penalty came from reply timing (−0.0229). The mean absolute reply-count error was 4.0 for the genetic router and 1.5 for entropy. Uniform achieved the lowest cohort loss, and fixed cohort achieved the lowest system loss. Against uniform, the genetic router improved system loss by 0.0029 while increasing cohort loss by 0.0264. The joint-gain criterion was unmet.

### When the calls ran

Hours are elapsed from the start of observed Day 2, December 20 at 17:11:09 UTC. An hour of 0 means the first hour and 23 means the last. The two seeds offered 96 total slots, 92 from the no-history cohort, and all slots had a visible reply target.

| Policy | Call hours across both seeds | Quota-forced calls | Valid LLM actions |
| --- | --- | ---: | --- |
| Genetic router | 23, 23, 23, 23 | 4 of 4 | 2 replies, 2 passes |
| Entropy | 0, 0, 0, 0 | 0 of 4 | 2 replies, 2 passes |
| Uniform | 1, 2, 2, 15 | 0 of 4 | 1 reply, 3 passes |
| Fixed cohort | 8, 12, 19, 23 | 0 of 4 | 1 reply, 3 passes |

The genetic router's calls ran between 16:23:30 and 16:57:40 UTC on December 21. Entropy routed in the first hour and reproduced the reply-time distribution more closely in this case. Eight of the 14 observed nested replies occurred in hours 0–5. The schedule and reply counts describe this discussion and these rollout seeds.

### Search and sensitivity checks

- **Genetic search.** Genetic, random, and coordinate search froze the same genome from the common initialization at checkpoint 2. All three ended with the same median best calibration fitness (0.0992) and held-out results. Depending on method and seed, the six candidate evaluations yielded only three or four different call-allocation patterns. The run showed no gain from the genetic search operators.
- **Observed Day 1 context.** With a bounded summary and examples in the prompt, the gain relative to entropy shifted by +0.0196 for cohort and +0.0248 for system. The resulting gains were +0.0013 and +0.0133, both below the 0.02 meaningful-gain threshold. The genetic router still spent all four calls in the final hour under the quota rule.
- **One-hour feed delay.** Relative to uniform, the delay changed the genetic router's gain by +0.0053 for cohort and +0.0224 for system. The delayed gains were −0.0211 and +0.0254. The simulator still had a visible reply target at all 96 slots, and three of the genetic router's four calls were forced.

### Verification and scope

Replay verified **236 complete rollouts, 22,656 decisions, and 468 LLM allocations**. Of those allocations, 412 were for development and 56 for Doomsday. There were 122 fallbacks overall, 121 on development and one on Doomsday. On Doomsday, the fallback occurred in the group-only refit. The genetic and entropy arms had zero fallbacks there. Exact-prompt reuse reduced the 468 allocations to 88 actual local generations. There were no API charges, and the run took about 6 minutes 26 seconds.

This is a pilot on one independent X event and one eligible cohort. Two paired schedules characterize simulation variability only within that event, so the runner produced no event-level confidence interval. The few optimizer candidates, the unvalidated reaction codebook, and the single local checkpoint limit the conclusions to the evaluated setup.

## Reproduce the run

Run from the repository root with the cached Qwen checkpoint, PyTorch 2.14.1, and Transformers 5.19.0. The measured run used Apple MPS with FP16.

```sh
HF_HUB_OFFLINE=1 python3 3_gecco/run_doomsday.py \
  --checkpoint /path/to/89644892e4d85e24eaac8bacfd4f463576704203 \
  --output 3_gecco/runs/doomsday-reproduction
```

The local run saved the [input audit](3_gecco/runs/doomsday-study/audit.json), [study configuration](3_gecco/runs/doomsday-study/config.json), [frozen policies](3_gecco/runs/doomsday-study/frozen.json), [machine-readable report](3_gecco/runs/doomsday-study/report.json), and [SQLite replay ledger](3_gecco/runs/doomsday-study/trace.sqlite). The run directory is local and ignored by Git. The [runner](3_gecco/run_doomsday.py) regenerates these files from the supplied CSV and the checkpoint.
