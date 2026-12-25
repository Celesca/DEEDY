# Budgeted social simulation for GECCO

The runner implements the protocol in the [draft paper](draft_paper.latex) and [research notes](research_notes.md). It reads local X and Facebook exports, fits a stochastic agent policy from calibration traces, and compares ways to allocate a fixed number of OpenRouter calls. A published action can change what later simulated agents read.

## Run from the repository root

The simulator requires Python 3.10 or later. Positive call budgets use only `OPENROUTER_API_KEY` in the root `.env`. The default is the dated GPT-4.1 Mini snapshot on OpenRouter's OpenAI endpoint. The CLI accepts a different model, endpoint provider, and price limits when the study specifies them.

```sh
python3 3_gecco/run.py audit 3_gecco/fixtures/synthetic.json

python3 3_gecco/run.py pilot 3_gecco/fixtures/synthetic.json \
  --output 3_gecco/runs/pilot --slots 8 --budgets 0,1 --one-trace

python3 3_gecco/run.py study 3_gecco/fixtures/synthetic.json \
  --output 3_gecco/runs/offline-study --slots 8 --calls 0
```

The pilot commands above make zero calls during the audit, one call during the matched ABM and uniform pilot, and zero calls during the full offline study. The fixture and zero-call study verify software behavior. Real inferences are needed to test routing, and approved empirical traces are needed to test the paper's claims.

For an empirical study, replace the fixture with an approved export and set `--calls`, `--slots`, `--rollout-seeds`, `--search-seeds`, `--evaluations`, and the metric thresholds from pilot results before running the holdout. Use `--plan` with the study arguments to print the exact number of decision requests and estimated inference cost at the configured token and price caps. An optional `--sweep 0,2,4,8` evaluates extra call budgets on selection events when there are eight or more slots. Setting a sweep budget equal to the slot count runs the all-LLM arm. Run directories are created once per execution.

## Local trace format

The [synthetic fixture](fixtures/synthetic.json) includes both platform formats, three chronological partitions, and two cross-platform holdout events. The root JSON object has an `events` array. Each element represents one platform's trace of one event.

| Field | Format |
| --- | --- |
| `event_id`, `platform`, `split` | Use the same event ID and split across linked X and Facebook traces. Platforms are `x` and `facebook`. Splits are `calibration`, `selection`, and `test` in chronological order. |
| `anchor`, `seeds` | Use an integer Unix timestamp or an ISO 8601 timestamp with a timezone. The anchor starts day 1. Supply launch posts available by the anchor. |
| `messages` | Normalized records have string `id`, `seed_id`, `parent_id`, `actor_key`, `text`, and `language` plus `at`. For seeds, omit `seed_id` and `parent_id`. |
| X records | The adapter reads `conversation_id`, `created_at`, `text`, `lang`, and the `replied_to` reference under `referenced_tweets`. |
| Facebook records | The adapter reads `post_id`, `created_time`, `message`, and `language`. Top-level comments can omit the parent. Flatten nested replies and keep their immediate `parent.id` or `parent_id`. Use `kind: "reply"` where the export identifies a nested reply whose parent is missing. |
| `actor_key`, `author_keys` | Supply stable pseudonyms on the records or a per-trace map from source actor IDs to the same pseudonyms. Keys used in history must match the message pseudonyms. |
| `history` | Each row has `actor_key`, `at`, and an optional positive `count`. Counts enter the cohort rule only within the pre-event lookback. The default lookback is 30 days. |

Use authorized English exports with the language field marked `en` or a variant such as `en-US`. An exported message can enter fitting or scoring after the adapter resolves its seed and chronological parent. The audit gives counts for timestamp, author and language coverage, missing parents, history linkage, and supported event days. Review coverage and permission to send text to the configured inference endpoint before running on real traces. SQLite and blinded samples contain message text.

## Protocol and outputs

- Synthetic activation schedules use calibration activity by cohort and hour. Since public traces omit impressions, the stochastic pass probability is a smoothed prior. The stochastic comment and reply text bank uses English calibration messages.
- All arms share an ABM day-1 warm-up. They score the same next 24 hours. One-day conditioning supplies a bounded prompt summary and examples of observed day 1. The feedback ablation delays day-2 synthetic posts while preserving the warm-up.
- An invalid output or failed OpenRouter request consumes its slot's call and falls back to the shared stochastic policy. Requests use a pinned model and provider, conservative UTF-8 prompt sizing with reserved chat overhead, a completion token limit, and provider price caps. The ledger reports the provider's actual usage when available and counts calls with missing usage separately.
- The study compares genetic, random and coordinate search with shared initial candidates and matched candidate and rollout budgets. It records checkpoint reevaluations on the selection split, then writes `frozen.json` before scoring the holdout. A study also evaluates fixed cohort, entropy, uniform, group-only, and context-only routing.
- `report.json` contains author-weighted cohort JSD, subtree JSD, hourly reply Wasserstein distance, count errors, per-event and platform-stratified paired effects, search records, and separate discovery and deployment usage totals. The pilot reaction codebook uses English question, opposition, and support cues with an “other” category. Human agreement should be measured on the study's data before interpreting the cohort metric.

Each scored rollout in the report has a `rollout_id`. Replay checks its recorded schedule, routing decisions, visibility, and action validity against the SQLite ledger. It reconstructs the public timeline without further API calls.

```sh
python3 3_gecco/run.py replay 3_gecco/runs/pilot/trace.sqlite ROLLOUT_ID
```

Use scored rollout IDs to generate a blinded sample. Have two coders independently label each target and then assemble their labels under `coder_1` and `coder_2` using `support`, `opposition`, `question`, or `other`. The audit reports raw agreement, Cohen's kappa, and agreement with the pilot codebook.

```sh
python3 3_gecco/run.py coding-sample 3_gecco/fixtures/synthetic.json \
  3_gecco/runs/pilot/trace.sqlite ROLLOUT_ID --size 4 > sample.json
python3 3_gecco/run.py coding-audit sample.json
```

Matplotlib is optional for plotting the search traces.

```sh
uv run --no-project --with matplotlib python 3_gecco/plot_search.py \
  3_gecco/runs/offline-study/report.json 3_gecco/runs/offline-study/optimizer.pdf

python3 -m unittest discover -s 3_gecco/tests
```
