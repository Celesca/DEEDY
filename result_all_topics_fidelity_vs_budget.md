# All-topic GLM budget–fidelity comparison

This experiment covers **all 20 topics** in the X export. Each topic has one 24-hour scored launch window and the same two rollout seeds. The pooled comparison gives each topic equal weight. Avengers: Doomsday contributes one topic and appears alongside the other 19 in the per-topic results.

## Protocol

| Setting | All-topic design |
| --- | --- |
| Window | Score the first 24 hours after the earliest visible seed post for each topic that satisfies the support rule. Earlier visible seeds from the preceding seven days can initialize the feed. |
| Support | Require at least four resolved English top-level comments, four nested replies, and at least three contributing authors in an eligible cohort. All 20 topics meet this rule in a launch window. Five topics have no qualifying seed window under the earlier Day 2 rule. |
| Simulation | Use 48 scored activation slots per topic and seed. Start at the seed posts. Route calls in that first 24-hour simulation, with the scored replies reserved as the reference. |
| Calibration | Fit the ABM on the other 19 topics before scoring each target topic. This is retrospective leave-one-topic-out evaluation, so calibration can include events recorded after the target. |
| Allocation | Use the same windowed rank rule for all topics, with a fixed ABM action-entropy score and one GLM call per window. At 48 calls, every slot goes to GLM. Invalid outputs fall back to the ABM. |
| Budgets | Use 0, 2, 4, 8, 12, 24, 36, and 48 calls per rollout, with paired seeds 17 and 29. |
| Model | Use GLM 5.3 Flash via OpenRouter's Z.AI FP8 endpoint, minimal reasoning, and a 384-token completion cap. |

This extends the scope of the [earlier five-topic Day 2 pilot](result_fidelity_vs_budget.md). The launch window, calibration split, and routing score differ, so the two runs measure distinct conditions. The shared [fidelity metrics](metrics.md) make the interpretation consistent.

## Capacity and interpretation

Nineteen of the 20 recorded windows have more than 48 messages. With at most one visible message per scored slot, this experiment measures how closely a fixed-size simulation reproduces the observed reaction, reply structure, and timing distributions. We report volume error separately so the call-budget effect can be read alongside the capacity limit. Increasing the budget also changes the number and length of the windows, so the sweep evaluates this routing family at each budget. The full panel supports a dataset-wide comparison of the tested configurations in a retrospective study of one X export.

## Reproduction

The zero-call baseline and eligibility audit can run offline with `--abm-only`. The full sweep uses the OpenRouter key in `.env`. Use its scored report to regenerate the pooled and per-topic figure.

```sh
python3 3_gecco/run_all_topic_budget_fidelity.py --abm-only \
  --output 3_gecco/runs/all-topic-abm-reproduction

SSL_CERT_FILE=/etc/ssl/cert.pem python3 3_gecco/run_all_topic_budget_fidelity.py \
  --output 3_gecco/runs/all-topic-glm-reproduction

python3 3_gecco/plot_budget_fidelity.py \
  3_gecco/runs/all-topic-glm-budget-fidelity/report.json \
  3_gecco/figures/glm_all_topics_budget_fidelity
```

[Runner](3_gecco/run_all_topic_budget_fidelity.py) · [Offline baseline and audit](3_gecco/runs/all-topic-launch-abm/report.json)
