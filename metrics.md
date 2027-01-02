# DEEDY evaluation metrics

DEEDY evaluates how closely a **simulated discussion** matches a **recorded discussion**. It scores generated messages from Day 2 against resolved messages from the corresponding 24-hour window in the X export. The observed Day 2 is the reference for scoring. Each rollout produces two primary losses, and lower values mean a closer match on the patterns being measured. [Scoring code](backend/metrics.py) · [Simulation architecture](architecture.md)

| Report field | What it measures |
| --- | --- |
| `group_loss` | Whether authors in the same activity cohort show similar mixes of comment and reply reactions. |
| `subtree_jsd` | Whether the simulated day has similar proportions of shallow, deep, small, and large reply trees. |
| `reply_wasserstein` | How far the distribution of replies shifts across the 24-hour window. |
| `system_loss` | The equal-weight average of `subtree_jsd` and `reply_wasserstein`. |
| `fitness` | The equal-weight average of `group_loss` and `system_loss`, used for policy search and descriptive ranking. |
| `counts.comment` and `counts.reply` | Observed and simulated message counts, absolute errors, and log-count errors. |

A score such as `group_loss = 0.0731` is a distribution distance on a 0–1 scale. The unit of evaluation is an event rollout. A zero loss means the measured distributions match.

## Worked example

This fictional example uses one event seed post and one activity cohort. The hours are measured from the start of Day 2. A message whose parent is the seed post is a **comment**. A message whose parent is another user message is a **nested reply**. The X pilot required at least four observed comments and four observed nested replies per event.

| Trace | ID | Author | Hour | Parent | Message | Action and reaction |
| --- | --- | --- | ---: | --- | --- | --- |
| Observed | O1 | A | 0 | Seed | “Good news.” | Comment / support |
| Observed | O2 | B | 1 | Seed | “Great update.” | Comment / support |
| Observed | O3 | C | 2 | O1 | “Where can I find details?” | Reply / question |
| Observed | O4 | A | 4 | O3 | “When does it start?” | Reply / question |
| Simulated | S1 | X | 0 | Seed | “Good news.” | Comment / support |
| Simulated | S2 | Y | 1 | Seed | “Great update.” | Comment / support |
| Simulated | S3 | Z | 4 | S1 | “Where can I find details?” | Reply / question |

### 1. Cohort behavior

The X pilots group authors using their recorded activity in the preceding 30 days. The groups have zero, one or two, or at least three prior posts. An observed cohort needs at least three distinct Day 2 authors to contribute to the pilot's cohort score. The reaction codebook assigns `question`, `opposition`, `support`, or `other` using fixed English cues and applies the same rules to both traces. For instance, a question mark takes priority over a support keyword.

Within each eligible cohort, turn each author's messages into proportions over the eight action/reaction categories, then average those proportions across authors. This gives frequent and occasional contributors equal weight. In the toy observed trace, A splits their weight equally between comment/support and reply/question, B contributes all their weight to comment/support, and C contributes all their weight to reply/question. In the simulated trace, X and Y contribute only comment/support and Z contributes only reply/question.

| Category | Observed author-weighted share | Simulated author-weighted share |
| --- | ---: | ---: |
| Comment / support | 1/2 | 2/3 |
| Reply / question | 1/2 | 1/3 |

DEEDY measures the gap with **Jensen–Shannon divergence (JSD)**. Let $P$ and $Q$ be the two distributions and $M=(P+Q)/2$ their midpoint. With base-2 logarithms,

$$
\operatorname{JSD}(P,Q)
= \tfrac{1}{2}\sum_i P_i\log_2(P_i/M_i)
 + \tfrac{1}{2}\sum_i Q_i\log_2(Q_i/M_i).
$$

Terms with zero mass are omitted. Here $P=(1/2,1/2)$, $Q=(2/3,1/3)$, and $M=(7/12,5/12)$, so the cohort loss is **0.0207**. With multiple eligible cohorts, `group_loss` averages their JSDs equally. An eligible observed cohort with no simulated messages gets a loss of 1. The pilot's reaction labels come from the lexical codebook. The CSV sentiment columns serve a different labeling scheme.

### 2. Reply trees and reply timing

**Reply trees.** Start a tree at each top-level comment on Day 2. Count the root and its reachable Day 2 descendants. Depth is the longest reply path from that root, with depth 0 for a comment with no replies. The default size bins are 1, 2–3, 4–7, and 8 or more. The depth bins are 0, 1, 2–3, and 4 or more. Compare the distribution over these size/depth pairs with JSD.

The toy observed trees have pairs $(3,2)$ and $(1,0)$. The simulated trees have $(2,1)$ and $(1,0)$. Both put half their mass on the single-comment bin. Their other halves occupy different bins, giving `subtree_jsd = 0.5000`.

**Reply timing.** Count nested replies in the 24 hourly bins and normalize each day's counts to shares. Replies to older threads can contribute to timing when they fall in Day 2. Compute Wasserstein-1 distance by summing the absolute gap between cumulative shares across the 23 boundaries between hours. Divide that distance by 23, the largest possible gap in hours.

In the toy trace, half of the observed replies occur in hour 2 and half in hour 4. All simulated replies occur in hour 4. Moving half the mass two hours gives $0.5\times2=1$ hour of distance. The scaled `reply_wasserstein` is **$1/23 \approx 0.0435$**. The simulator therefore has

$$
\text{system loss}=\frac{0.5000+1/23}{2}\approx 0.2717,\qquad
\text{fitness}=\frac{0.0207+0.2717}{2}\approx 0.1462.
$$

For the tree or timing metric, two empty distributions yield 0. An empty distribution on just one side yields 1.

### 3. Volume and inference diagnostics

The observed toy discussion contains two comments and two nested replies. The simulated discussion contains two comments and one nested reply. Comment count error is 0, and reply count error is 1. The reply log-count error is $|\ln(1+2)-\ln(1+1)|=\ln(3/2)\approx0.4055$. The log form makes count discrepancies easier to compare across events with different traffic. The model-comparison report's `mean_log_volume_error` averages the comment and reply log errors.

Volume is a separate check because normalized distributions can agree even when one discussion is much smaller. Routing diagnostics show the zero-based Day 2 slots that received calls, how many were globally forced by the remaining quota, and which LLM actions fell back to the ABM. An invalid LLM response still uses its allocated call. The usage section gives reported cost, tokens, and calls with missing usage. [Routing diagnostics](backend/diagnostics.py) · [Usage accounting](backend/simulation.py)

## How policies and models are compared

1. **Match the runs.** Pair the same event, platform, and rollout seed. In a router comparison, hold the LLM, activation schedule, and call budget fixed. In a model comparison, hold the router and simulation schedule fixed while swapping the model deployment. Use policies chosen on development data to score held-out events.
2. **Subtract losses within each pair.** Gain is baseline loss minus candidate loss. A positive gain favors the candidate. Average pairs within an event, then compare events. The cross-platform study balances platforms. The X-only follow-up gives each event equal weight because each event uses the same number of rollout seeds.
3. **Check both primary endpoints.** The study's default joint claim requires the lower bound of each event-cluster 95% interval to reach a gain of 0.02. It also requires the mean tree and timing gains to be at least −0.02 each and the mean comment and reply log-count gains to be at least −0.10 each. Combined fitness is useful for ordering candidates. The study's joint criterion uses the two primary losses and these component and volume checks.
4. **Read the uncertainty at the event level.** The paired bootstrap resamples events. Three simulation seeds for Doomsday give three paired rollouts of one event, so its event-level interval is `null`. A small descriptive difference can inform a follow-up even when the evidence supports no general claim. [Paired comparison code](backend/experiment.py)

## Real example from the Doomsday runs

This compares the saved **local Qwen** entropy and windowed-rank routers. Both had 48 slots, two LLM calls per rollout, and seeds 17, 29, and 53. The observed target had 25 comments and 14 nested replies.

| Day 2 metric ↓ | Entropy | Windowed rank | Gain |
| --- | ---: | ---: | ---: |
| Cohort loss | 0.0747 | 0.0731 | +0.0016 |
| Reply-tree JSD | 0.0759 | 0.0625 | +0.0134 |
| Reply-time Wasserstein | 0.1143 | 0.1096 | +0.0047 |
| System loss | 0.0951 | 0.0860 | +0.0091 |
| Mean log volume error | 0.1547 | 0.1596 | −0.0049 |

Windowed rank's system gain comes from both components, with the larger change in reply trees. Its volume error increased slightly. Both primary gains fell below 0.02, and the single-event comparison has no event-level confidence interval. The result shows a better match on the two primary measures for this revisit. [Doomsday paired results](3_gecco/runs/openrouter-model-comparison/report.json) · [Routing follow-up write-up](result_doomsday_followup.md)

For a **model** comparison, keep windowed rank fixed. On the four other topics, GLM scored **0.0877** on cohort behavior compared with Qwen's **0.0915**. On system behavior, GLM scored **0.1581** compared with Qwen's **0.1536**. The two endpoints favor different models. The benchmark matches call allocations, while the deployment settings document differences in output limits and required reasoning. [OpenRouter model comparison](result_openrouter_model_comparison.md)

## Read the generated report

Run these commands from the repository root. The first prints mean paired gains and event-level intervals. The second shows the measured losses, counts, calls, and fallbacks for each Doomsday rollout of Qwen's windowed router.

```sh
jq '.doomsday.windowed_vs_entropy.qwen_local.pooled |
  {group_loss, system_loss, subtree_jsd, reply_wasserstein}' \
  3_gecco/runs/openrouter-model-comparison/report.json

jq '.test.qwen_local.windowed_rank.rows[] |
  select(.event_id == "avengers-doomsday") |
  {seed, rollout_id, group_loss, system_loss, counts, routing, usage}' \
  3_gecco/runs/openrouter-model-comparison/report.json
```
