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

The audit and the full offline study make zero calls. The matched ABM and uniform pilot makes one call. The fixture verifies software behavior. Testing the paper's claims requires approved empirical traces and live inference.

## Prepare an empirical study

1. Audit approved exports. Review observed day-2 replies, top-level comments, and distinct authors in each pre-event cohort alongside parent, timestamp, and history coverage. The shared `--min-roots`, `--min-replies`, `--min-authors`, and `--min-cohorts` options expose the eligibility decisions in `audit` and enforce the same rules in `pilot` and `study`. Save the audit and document any exclusions.
2. Run a development pilot on the selection events. Use `--repeats` with fixed `--rollout-seeds` to measure score variation across repeated requests on the same schedule, and include multiple rollout seeds to measure spread across schedules. `--genomes` accepts a JSON object of named arrays of ten values in `[-2, 2]` and tests each genome at each positive pilot budget. The order is listed under `genome_fields` in `config.json`. Use `--plan` to inspect the call count before running.
3. Use the pilot to set `--calls`, `--slots`, `--rollout-seeds`, `--search-seeds`, `--evaluations`, the metric thresholds, and `--min-test-events` for the study. Cross-platform traces with the same event ID count as one independent event. Complete the blinded coding audit before the primary comparison.

An optional `--sweep 0,2,4,8` evaluates extra call budgets on selection events when there are eight or more slots. A budget equal to the slot count runs the all-LLM arm. Run directories are created once per execution.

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
- Each panel reports how often a visible reply target was available, calls and opportunities by cohort and hour, and the share of calls required by the remaining quota. The search report counts distinct call allocations across candidates on the same calibration panel. These summaries describe the tested schedules.

Each scored rollout in the report has a `rollout_id`. Replay checks its recorded schedule, routing decisions, visibility, and action validity against the SQLite ledger. It reconstructs the public timeline without further API calls.

```sh
python3 3_gecco/run.py replay 3_gecco/runs/pilot/trace.sqlite ROLLOUT_ID
```

Use scored rollout IDs to generate a blinded sample with each message and its immediate parent. Give coders the sample and keep the provenance file separate. Have two coders independently label each target, then assemble their labels under `coder_1` and `coder_2` using `support`, `opposition`, `question`, or `other`. The audit reports raw agreement, Cohen's kappa, and agreement with the pilot codebook overall and by source, platform, and cohort.

```sh
python3 3_gecco/run.py coding-sample 3_gecco/fixtures/synthetic.json \
  3_gecco/runs/pilot/trace.sqlite ROLLOUT_ID --size 4 \
  --provenance 3_gecco/runs/pilot/sample-provenance.json > 3_gecco/runs/pilot/sample.json
python3 3_gecco/run.py coding-audit 3_gecco/runs/pilot/sample.json \
  --provenance 3_gecco/runs/pilot/sample-provenance.json
```

With enough messages from every source, use `--balance-sources` and a sample size divisible by three to sample equally from observed, ABM, and LLM messages. Messages produced by the ABM after an LLM fallback count as ABM messages.

Matplotlib is optional for plotting the search traces.

```sh
uv run --no-project --with matplotlib python 3_gecco/plot_search.py \
  3_gecco/runs/offline-study/report.json 3_gecco/runs/offline-study/optimizer.pdf

python3 -m unittest discover -s 3_gecco/tests
```
