# GLM 5.3 Flash budget–fidelity pilot

**The best tested combined loss came at 12 calls per rollout across the four comparison topics and at four calls on Doomsday.** The 48-call condition was worse on both panels. The curves support a Pareto comparison of the tested budgets. They yielded no stable knee.

Every rollout runs the full 48-slot Day 1 warm-up and the full 48-slot Day 2 simulation. A budget of two calls means GLM can act at two of the Day 2 opportunities, with the ABM handling the remaining slots. At 48 calls, GLM is invoked for every Day 2 opportunity. The warm-up stays ABM-only so the budget comparison uses the same starting discussion. Invalid LLM actions still spend their slots and fall back to the ABM.

## Protocol

- Tested `K = 0, 2, 4, 8, 12, 24, 36, 48` calls per rollout. This covers 0%, 4.2%, 8.3%, 16.7%, 25%, 50%, 75%, and 100% of Day 2 opportunities.
- Held the frozen windowed-rank scoring weights, the activation schedules, and the text prompt fixed. Each positive budget reserves one call per slot window. At 100%, every window has one slot, so every allocation is required by design.
- Used `z-ai/glm-5.3-flash` on the Z.AI FP8 endpoint through OpenRouter, with minimal reasoning, temperature 0 and a 384-token completion limit. The price ceilings were $0.20 per million prompt tokens and $0.60 per million completion tokens. The call cap was 1,340 across the sweep.
- Used the two paired simulation seeds 17 and 29 on each of five X events. The four comparison topics were UnitedHealthcare, Pope Leo XIV, Jensen Huang, and Astra launch. Doomsday is displayed separately because it informed prior routing development. Calibration remained on KPop Demon Hunters.
- Scored the existing [cohort and system losses](metrics.md), and tracked mean log volume error and fallbacks separately. The recorded Day 2 reference was scored locally.

## Pareto and knee methods

The **Pareto frontier** answers which tested budgets offer distinct trade-offs. Each point has three quantities to minimize, $(K,\text{cohort loss},\text{system loss})$. A point is dominated when another uses no more calls, has no higher loss on either endpoint, and improves at least one of those three quantities. The frontier uses allocated calls, a fully observed resource count. Reported costs are tracked separately.

A **knee** identifies where improvement tapers off on a single cost–loss curve. The pilot uses the mean of cohort and system losses, checks that the raw curve is nonincreasing, and applies a discrete Kneedle-style check with $S=1$ to the normalized gain-minus-budget curve. To report a stable knee, the pooled curve, both seed curves, and the leave-one-event-out curves must select the same tested budget. [Satopää et al., *Finding a “Kneedle” in a Haystack*](https://doi.org/10.1109/ICDCSW.2011.20)

## Measured results

![Four-panel GLM budget–fidelity figure with the two loss curves, Pareto status, and volume error](3_gecco/figures/glm_budget_fidelity.png)

Lower loss means a closer match to the observed discussion. The four-topic columns average events equally. The Doomsday columns average the same two schedules on that event. Fallbacks count all five events.

| Calls | Day 2 share | Four topics cohort ↓ | Four topics system ↓ | Four topics combined ↓ | Doomsday cohort ↓ | Doomsday system ↓ | Doomsday combined ↓ | Fallbacks / allocations | Reported cost |
| ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | 0.0% | 0.0805 | 0.1586 | 0.1195 | 0.0904 | 0.0900 | 0.0902 | 0 / 0 | $0.00000 |
| 2 | 4.2% | 0.0814 | 0.1599 | 0.1207 | 0.0991 | 0.0953 | 0.0972 | 5 / 20 | $0.00154 |
| 4 | 8.3% | 0.0858 | **0.1473** | 0.1166 | **0.0777** | **0.0777** | **0.0777** | 8 / 40 | $0.00304 |
| 8 | 16.7% | 0.0800 | 0.1603 | 0.1201 | 0.0858 | 0.1066 | 0.0962 | 16 / 80 | $0.00609 |
| 12 | 25.0% | **0.0782** | 0.1501 | **0.1142** | 0.0819 | 0.1088 | 0.0953 | 24 / 120 | $0.00913 |
| 24 | 50.0% | 0.1073 | 0.1789 | 0.1431 | 0.1380 | 0.1455 | 0.1418 | 48 / 240 | $0.01838 |
| 36 | 75.0% | 0.1549 | 0.2009 | 0.1779 | 0.1694 | 0.1660 | 0.1677 | 76 / 360 | $0.02671 |
| 48 | 100.0% | 0.2054 | 0.2896 | 0.2475 | 0.4419 | 0.0963 | 0.2691 | 98 / 480 | $0.03501 |

- **Four comparison topics.** At 12 calls, cohort and system losses were lower than the ABM's by 0.0023 and 0.0085, respectively. The descriptive event-bootstrap intervals were [−0.0067, 0.0106] and [−0.0039, 0.0218]. Four calls achieved the lowest system loss, while 12 achieved the lowest cohort and combined losses. The measured Pareto budgets were **0, 4, 8, and 12**. At 12 calls, both losses were lower than at 24, 36, and 48 calls, using fewer calls. Eight calls had a small cohort advantage over the lower-budget points.
- **Doomsday.** Four calls improved cohort loss by 0.0126 and system loss by 0.0123 versus the ABM. The measured Pareto budgets were **0 and 4**. The gains at four calls stayed below the paper's 0.02 threshold and the single-event revisit has no event-level confidence interval.
- **Full-budget behavior.** Across the five events, GLM produced 335 replies and 47 comments in the 382 accepted actions at 48 calls. In the two Doomsday runs at 48 calls, there were zero fallbacks. The simulator averaged **1.5 top-level comments and 46.5 nested replies**, while the recorded day had **25 comments and 14 nested replies**. The action mix and volume drifted even though system loss stayed close to the zero-call score. Normalized reply metrics can give similar values when actual counts differ sharply.
- **Knee check.** The combined-loss curves were nonmonotone on both panels. Both comparison-topic seed curves and all four leave-one-event-out curves were nonmonotone too. The pilot therefore reported no knee. Use the Pareto points to describe the tested trade-offs and use Kneedle when a single loss curve shows a repeatable taper in gains.

The higher budgets also change how much discretion the windowed rule has. Every call at 24 and 36 was triggered by its window deadline because those windows contain at most two slots. At 48, all slots are assigned to GLM by construction. These results describe scaling this routing family and model together.

## Replay, cost, and reproduction

Replay verified **80 rollouts, 7,680 decisions, and 1,340 GLM allocations**. The run took approximately 5 minutes 43 seconds. There were 275 ABM fallbacks, including 272 `invalid_action_json` and three `invalid_seed` cases. OpenRouter reported **$0.09989** for 1,075 calls and omitted cost for 265. The per-budget dollar figures in the table are reported amounts and exclude those missing charges.

Run from the repository root. The first command runs the live sweep using the configured OpenRouter key. The second regenerates the figure from its results with Matplotlib.

```sh
SSL_CERT_FILE=/etc/ssl/cert.pem python3 3_gecco/run_budget_fidelity.py \
  --output 3_gecco/runs/glm-budget-reproduction

python3 3_gecco/plot_budget_fidelity.py \
  3_gecco/runs/glm-budget-fidelity/report.json \
  3_gecco/figures/glm_budget_fidelity
```

[Generated report](3_gecco/runs/glm-budget-fidelity/report.json) · [Run configuration](3_gecco/runs/glm-budget-fidelity/config.json) · [Replay ledger](3_gecco/runs/glm-budget-fidelity/trace.sqlite) · [Vector figure](3_gecco/figures/glm_budget_fidelity.pdf)
