# Doomsday routing follow-up

## Why the original router stalled

The genetic algorithm fit a threshold policy that could satisfy its call budget while deferring every call. In the original Doomsday ledger it evaluated the score on the first 46 slots of each rollout. The best score-minus-threshold margin was −1.4445 on seed 17 and −0.0127 on seed 29. The score never crossed the threshold. The quota then selected the final two slots in each rollout. The genetic, random, and coordinate searches all froze the same genome from their shared initial candidates. The fitness function scored the resulting trajectories and had no term that distinguished a score-based allocation from a quota-forced one. [Original pilot](result_doomsday.md) · [GECCO routing and fitness equations](3_gecco/draft_paper.tex)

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

## What changes when the ABM gets more or fewer slots

I ran a separate zero-LLM experiment with 12 schedules per event. A fixed-slot search found 36 slots best for volume on development. Another ABM variant used the observed Day 1 message count to size Day 2 activity. Its rule divided the development Day 2-to-Day 1 ratio (0.0617) by the development ABM's publication rate (0.6892) and multiplied by the observed Day 1 count, with a 24–192 slot bound. This feeds the simulator a timestamp-safe first-day count and changes the number of slots in both simulated days. It is a conditioned volume experiment.

| Zero-call policy | Fresh-event cohort loss ↓ | Fresh-event system loss ↓ | Fresh-event mean log volume error ↓ | Doomsday cohort loss ↓ | Doomsday system loss ↓ | Doomsday mean log volume error ↓ |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Fixed 48 slots | 0.0977 | 0.1684 | 0.7859 | 0.1006 | 0.1214 | 0.1887 |
| Development-fit 36 slots | 0.1059 | 0.1720 | 0.8930 | 0.1317 | 0.1307 | 0.4609 |
| Day 1-scaled slots | 0.0934 | 0.1691 | 0.4214 | 0.1213 | 0.1327 | 0.4032 |

Day 1 scaling lowered fresh-event average log volume error by **46%**. It brought mean simulated volume from 33.2 to 57.6 messages against 66.0 observed across those events. Fresh-event cohort loss improved by 0.0043 and system loss increased by 0.0007. For Doomsday it allocated 38 slots and worsened volume and both fidelity endpoints. The global 36-slot setting fit the smaller development events and transferred poorly. This isolates one mechanism for improvement: estimating how many opportunities to simulate can improve post volume even before an LLM is used. Action mix and reply timing still need their own validation. [Activation experiment data](3_gecco/runs/activation-followup/report.json)

## Code and reproduction

- Added scheduled and windowed-rank routing to the existing simulator. The original policy retained its score, threshold, and pacing. All 236 ledgers from the original pilot replayed with the updated backend. [Routing implementation](backend/policies.py)
- Added the follow-up experiment runner and factored out the local prompt cache so independent rollouts could batch model inference. Added a quota and replay regression check. [Follow-up runner](3_gecco/run_routing_followup.py) · [Local model adapter](3_gecco/run_doomsday.py) · [Protocol tests](3_gecco/tests/test_protocol.py)
- The GECCO manuscript, its PDF, and the original experiment results remain as written. These follow-up findings are recorded here.

Run from the repository root with the cached Qwen3-VL-2B-Instruct checkpoint (`89644892e4d85e24eaac8bacfd4f463576704203`). The live study used PyTorch 2.14.1, Transformers 5.19.0, Apple MPS, FP16 and batches of up to eight prompts.

```sh
HF_HUB_OFFLINE=1 python3 3_gecco/run_routing_followup.py \
  --checkpoint /path/to/89644892e4d85e24eaac8bacfd4f463576704203 \
  --output 3_gecco/runs/routing-reproduction

python3 3_gecco/run_routing_followup.py --activation-only \
  --output 3_gecco/runs/activation-reproduction
```

The local, Git-ignored outputs include the [live report](3_gecco/runs/routing-followup/report.json), [frozen routing arms](3_gecco/runs/routing-followup/frozen.json), [routing ledger](3_gecco/runs/routing-followup/trace.sqlite), and [activation report](3_gecco/runs/activation-followup/report.json).
