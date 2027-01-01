# Doomsday routing follow-up

With two calls per rollout, windowed ranking improved both measured losses on the Doomsday revisit and prevented all six calls from accumulating at the end. The improved timing did not produce a transferable joint gain on the four fresh events. Adjusting the number of ABM decision slots addressed a different problem and reduced fresh-event post-count error.

## Why the original router stalled

The genetic algorithm fit a threshold policy that could satisfy its call budget while deferring every call. In the original Doomsday ledger it evaluated the score on the first 46 slots of each rollout. The best score-minus-threshold margin was −1.4445 on seed 17 and −0.0127 on seed 29. The score never crossed the threshold. The quota then selected the final two slots in each rollout. The genetic, random, and coordinate searches all froze the same genome from their shared initial candidates. The fitness function scored the resulting trajectories and had no term that distinguished a score-based allocation from a quota-forced one. [Original pilot](result_doomsday_first_try.md) · [GECCO routing and fitness equations](3_gecco/draft_paper.tex)

The two decision paths also share the same activation schedule, so a router cannot fix every kind of error. Each simulated slot can produce at most one visible message. A 48-slot day therefore cannot match the 72, 73, or 101 observed messages in three of the new events, even if every agent posts. The model weights for passing, commenting, and replying further limit the expected volume. Public traces show posted actions and omit exposure and pass opportunities, so the simulator estimates those opportunities from its own calibration rules.

## What was tested

I kept the same KPop Demon Hunters ABM calibration and earlier Labubu policy-selection window. Four other topics in the export served as fresh tests. I report Doomsday separately because its original result informed the follow-up. Each topic was tested on its own 24-hour Day 2 window. The panels met the prior four-comment and four-reply minima. They only supported scoring the cohort with no recorded prior activity.

| Panel | Topic | Observed top-level comments | Observed nested replies |
| --- | --- | ---: | ---: |
| Fresh X test | UnitedHealthcare follow-up discussion | 33 | 39 |
| Fresh X test | Election of Pope Leo XIV topic | 9 | 9 |
| Fresh X test | Jensen Huang topic | 63 | 10 |
| Fresh X test | Astra launch topic | 46 | 55 |
| Doomsday revisit | Avengers Doomsday | 25 | 14 |

The live comparisons used 48 slots, three paired rollout seeds, and the same local Qwen checkpoint and prompt. The two-call panel included the original genetic policy, entropy, uniform, fixed cohort, first two slots, last two slots, and an evenly spread schedule. I also tested two changes.

- **Windowed rank routing** keeps the original genetic weights and ranks each current score against earlier scores in its slot window. It gives each of two windows one call, starts considering calls after the first quarter of each window, and relaxes the required rank toward a deadline about three-quarters through the window. This limits deferral while retaining online context-based decisions. At four calls it uses four windows.
- **Grid search over call slots** evaluates nine fixed two-call schedules on development data. One selection uses the paper's equal-weight loss. The other adds 0.10 times the mean absolute log count error for comments and replies. The policy chosen by the paper objective used slots 0 and 24. The volume-penalized policy used slots 12 and 36, identical to the spread control. These are zero-based slot indices. Entropy again had the best development fitness among the three original simple baselines.

## Two-call results

Lower is better. Each cell averages three schedules per event. The fresh columns average the four previously unused events equally. The Doomsday columns use the same event as the first pilot and add seed 53.

| Policy | Fresh cohort loss ↓ | Fresh system loss ↓ | Fresh combined loss ↓ | Doomsday cohort loss ↓ | Doomsday system loss ↓ |
| --- | ---: | ---: | ---: | ---: | ---: |
| Zero-LLM ABM | 0.0904 | 0.1582 | 0.1243 | 0.0830 | 0.0978 |
| Original genetic router | 0.0949 | 0.1496 | 0.1223 | 0.0868 | 0.1159 |
| Entropy / first two slots | 0.0968 | 0.1582 | 0.1275 | 0.0747 | 0.0951 |
| Uniform | 0.0943 | 0.1529 | 0.1236 | 0.0735 | 0.1060 |
| Fixed cohort | 0.0907 | 0.1493 | **0.1200** | 0.0841 | 0.0895 |
| Last two slots | 0.0958 | 0.1526 | 0.1242 | 0.0871 | 0.1040 |
| Evenly spread / volume grid | 0.0914 | 0.1538 | 0.1226 | 0.0883 | 0.0962 |
| Windowed rank | 0.0915 | 0.1536 | 0.1225 | **0.0731** | **0.0860** |
| Paper-loss grid | 0.0911 | 0.1586 | 0.1249 | 0.0735 | 0.0970 |

**Doomsday.** Windowed rank improved cohort loss from 0.0868 to 0.0731 and system loss from 0.1159 to 0.0860 relative to the original router. Global quota-forced calls fell from five of six to zero of six. Its call slots were (6, 33), (8, 31), and (12, 31). The original router spent all six allocations in the final six hours, and its first two runs reproduced the original losses exactly. Against entropy, the new router's gains were 0.0016 and 0.0091, below the paper's 0.02 threshold on each endpoint. The new rule helped in this revisit, with one fallback in six allocations.

**Fresh topics.** Windowed rank eliminated the 16 of 24 global quota-forced calls in the original genetic router. It improved cohort loss by 0.0034 and increased system loss by 0.0040 relative to that router. Against entropy its gains were 0.0053 and 0.0047, with descriptive event-bootstrap intervals of [−0.0004, 0.0096] and [−0.0102, 0.0196], respectively. Fixed cohort had the lowest mean combined loss and improved on entropy by 0.0062 for cohort and 0.0089 for system, below the paper's targets. The original genetic router also had small mean gains over entropy on the fresh topics (+0.0019 and +0.0086). Ten of the 24 calls from the spread policy ran in hours 0–5 and ten in hours 12–17. It had zero fallbacks and improved cohort loss against entropy on all four topics, while its system gain varied by topic.

All 30 two-call allocations made by windowed rank across the five topics crossed its rank threshold before their window deadlines. No two-call policy met the joint-gain criterion. The four new X topics support a descriptive cross-event comparison. For a two-sided exact paired sign-flip test on four events, the smallest obtainable p-value is 0.125. There is no event-level confidence interval for the single Doomsday revisit. The three simulated schedules per topic are paired repeats within an event.

## Four-call sensitivity

| Policy | Fresh cohort loss ↓ | Fresh system loss ↓ | Doomsday cohort loss ↓ | Doomsday system loss ↓ |
| --- | ---: | ---: | ---: | ---: |
| Entropy, four calls | 0.0961 | 0.1636 | 0.0771 | 0.0990 |
| Uniform, four calls | 0.0957 | 0.1600 | 0.0716 | 0.1034 |
| Windowed rank, four calls | 0.0922 | 0.1515 | 0.0999 | 0.0900 |

At equal four-call budgets, windowed rank improved both losses over entropy on each of the four fresh topics. Its average gains were 0.0038 for cohort and 0.0121 for system, with a two-sided sign-flip p-value of 0.125 for each. Both gains are below 0.02. The four-call router used a window deadline for six of 48 fresh-event allocations. On Doomsday, increasing the windowed router's budget from two to four made both losses worse. The simple fixed-cohort policy at two calls still had the lowest combined loss across the fresh topics.

## What changes when the ABM gets more or fewer slots

I ran a separate zero-LLM experiment with 12 schedules per event. A fixed-slot search found 36 slots best for volume on development. Another ABM variant used the observed Day 1 message count to size Day 2 activity. Its rule divided the development Day 2-to-Day 1 ratio (0.0617) by the development ABM's publication rate (0.6892) and multiplied by the observed Day 1 count, with a 24–192 slot bound. This feeds the simulator a timestamp-safe first-day count and changes the number of slots in both simulated days. It is a conditioned volume experiment.

| Zero-call policy | Fresh-event cohort loss ↓ | Fresh-event system loss ↓ | Fresh-event mean log volume error ↓ | Doomsday cohort loss ↓ | Doomsday system loss ↓ | Doomsday mean log volume error ↓ |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Fixed 48 slots | 0.0977 | 0.1684 | 0.7859 | 0.1006 | 0.1214 | 0.1887 |
| Development-fit 36 slots | 0.1059 | 0.1720 | 0.8930 | 0.1317 | 0.1307 | 0.4609 |
| Day 1-scaled slots | 0.0934 | 0.1691 | 0.4214 | 0.1213 | 0.1327 | 0.4032 |

Day 1 scaling lowered fresh-event average log volume error by **46%**. It brought mean simulated volume from 33.2 to 57.6 messages against 66.0 observed across those events. Fresh-event cohort loss improved by 0.0043 and system loss increased by 0.0007. For Doomsday it allocated 38 slots and worsened volume and both fidelity endpoints. The global 36-slot setting fit the smaller development events and transferred poorly. This isolates one mechanism for improvement: estimating how many opportunities to simulate can improve post volume even before an LLM is used. Action mix and reply timing still need their own validation. [Activation experiment data](3_gecco/runs/activation-followup/report.json)

## What this means for the paper

The results support treating opportunity volume, call placement, and policy search as three empirical questions. Adjusting opportunity volume improved one measured property on fresh events. Changing call placement improved two measured properties on Doomsday. The experiment still lacks evidence that evolutionary search discovers a policy that consistently improves both fidelity endpoints over simpler controls. Optimizing the paper's fitness only rewards the patterns measured by that fitness. It does not establish that simulated people behave like real people outside those measurements.

For the paper's next test, the comparison should retain the original router and the simple fixed and spread controls, show the fraction of calls genuinely triggered by the score, and check the post-volume limits imposed by the activation schedule. The paper's joint claim should depend on held-out comparisons with meaningful gains on both endpoints, with the reaction codebook validated and enough independent events to estimate variation. This run used a tiny development panel, one model, one platform, and one scorable cohort per event.

## Code and reproduction

- Added scheduled and windowed-rank routing to the existing simulator. The original policy retained its score, threshold, and pacing. All 236 ledgers from the original pilot replayed with the updated backend. [Routing implementation](backend/policies.py)
- Added the follow-up experiment runner and factored out the local prompt cache so independent rollouts could batch model inference. Added a quota and replay regression check. [Follow-up runner](3_gecco/run_routing_followup.py) · [Local model adapter](3_gecco/run_doomsday.py) · [Protocol tests](3_gecco/tests/test_protocol.py)
- The [updated GECCO draft](3_gecco/draft_paper.pdf) documents the windowed router and pilot protocol. The [architecture guide](architecture.md) maps the pipeline to its generated reports.

Replay verified 264 live-study rollouts, 25,344 decisions, and all 584 allocated calls. There were 54 fallbacks, including 36 among the 480 test allocations. Exact-prompt reuse reduced the live job to 311 generations. The zero-LLM activity experiment replayed 372 rollouts and 47,904 decisions. All 12 protocol tests passed.

Run from the repository root with the cached Qwen3-VL-2B-Instruct checkpoint (`89644892e4d85e24eaac8bacfd4f463576704203`). The live study used PyTorch 2.14.1, Transformers 5.19.0, Apple MPS, FP16 and batches of up to eight prompts.

```sh
HF_HUB_OFFLINE=1 python3 3_gecco/run_routing_followup.py \
  --checkpoint /path/to/89644892e4d85e24eaac8bacfd4f463576704203 \
  --output 3_gecco/runs/routing-reproduction

python3 3_gecco/run_routing_followup.py --activation-only \
  --output 3_gecco/runs/activation-reproduction
```

The local, Git-ignored outputs include the [live report](3_gecco/runs/routing-followup/report.json), [frozen routing arms](3_gecco/runs/routing-followup/frozen.json), [routing ledger](3_gecco/runs/routing-followup/trace.sqlite), and [activation report](3_gecco/runs/activation-followup/report.json).
