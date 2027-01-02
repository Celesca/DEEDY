# DEEDY simulation architecture

DEEDY takes a recorded X discussion and simulates a new discussion from its public seed posts. An agent-based model (ABM) handles most decisions. A router decides when a simulated agent gets an LLM call. The experiment compares the simulated Day 2 with the recorded Day 2 and writes a machine-readable report and a replayable decision log.

## Find the Doomsday reports

| Run | Read the results | Inspect the generated files |
| --- | --- | --- |
| Original Avengers: Doomsday pilot | [Original write-up](result_doomsday_first_try.md) | [Report JSON](3_gecco/runs/doomsday-study/report.json) · [Decision log](3_gecco/runs/doomsday-study/trace.sqlite) |
| Windowed-routing follow-up | [Follow-up write-up](result_doomsday_followup.md) | [Report JSON](3_gecco/runs/routing-followup/report.json) · [Decision log](3_gecco/runs/routing-followup/trace.sqlite) |
| Zero-LLM activity experiment | [Activity results in the follow-up write-up](result_doomsday_followup.md#what-changes-when-the-abm-gets-more-or-fewer-slots) | [Report JSON](3_gecco/runs/activation-followup/report.json) · [Decision log](3_gecco/runs/activation-followup/trace.sqlite) |

The follow-up report includes five topics. Find Doomsday under event ID `avengers-doomsday` and its paired baseline comparison under `doomsday_vs_baseline`. The Markdown write-ups summarize the results for readers. The runner writes the JSON and SQLite files to the directory passed as `--output`. The existing runs under `3_gecco/runs/` are local and Git-ignored.

## How input becomes output

```mermaid
flowchart TD
    X["Labeled X export"] --> A["Normalize timestamps, seed IDs and parent links"]
    A --> C["Calibration event<br/>Fit activity profiles, action rules and text templates"]
    A --> D["Selection event<br/>Compare schedules and freeze rules"]
    A --> E["Public seed posts<br/>Initialize the event timeline"]
    A --> T["Recorded Day 2<br/>Evaluation reference"]
    C --> D
    C --> W["Simulate Day 1 with the ABM"]
    E --> W
    W --> F["Day 2 slot<br/>Build the agent's visible feed"]
    D --> R{"Router<br/>Check score, window and budget"}
    F --> R
    R -->|ABM slot| B["Stochastic ABM action"]
    R -->|LLM slot| L["Local Qwen action"]
    B --> V["Validate pass, comment or reply"]
    L --> V
    V -->|LLM error or invalid action| B
    V -->|Valid action| S["Record the decision and update the timeline"]
    S -->|Next slot| F
    S -->|Rollout complete| M["Score the simulated Day 2"]
    T --> M
    S --> DB["trace.sqlite<br/>Replayable decisions and generated messages"]
    M --> J["report.json<br/>Losses, counts, usage and comparisons"]
    DB --> J
```

1. **Prepare the trace.** Read the [labeled X export](data/deedy_x_replies_labeled_2026-12-31.csv). The runners group posts by event, pick a seed-post timestamp, and use visible seed posts from the preceding seven days. The loader keeps English messages with usable timestamps, author keys, and resolved replies. It uses the previous 30 days of recorded activity to group authors. The original sentiment labels are kept in the input audit. Cohort scoring uses the pilot's own reaction codebook. [CSV adapter](3_gecco/run_doomsday.py) · [Event loader](backend/data.py)
2. **Calibrate and freeze.** KPop Demon Hunters supplies the ABM activity profiles and text templates. Labubu supplies policy selection and selects entropy as the main simple baseline. The follow-up freezes the candidate schedules and compares them on four later topics. It keeps Doomsday separate because its first run informed the revised controller. Doomsday starts at the December 19, 2026 Marvel seed, with four visible seed posts and a scored Day 2 reference of 25 top-level comments and 14 nested replies. [Follow-up runner](3_gecco/run_routing_followup.py) · [Input audit](3_gecco/runs/routing-followup/audit.json)
3. **Generate the simulation.** A seed controls the ABM schedule and random decisions. In the live follow-up, each arm has 48 slots per day. A slot is an opportunity for one agent to act. Day 1 is a simulated ABM warm-up. On Day 2, the agent sees the seed posts, recent simulated messages, and recent replies directed at it. The ABM samples a legal action and uses a calibration text template for a post. The live arm runs a local Qwen3-VL-2B-Instruct checkpoint with a bounded prompt and asks for an action, a parent, and text. An invalid LLM action spends its allocation and falls back to the ABM. Each recorded comment or reply can change what the next agent sees. [Simulation loop](backend/simulation.py) · [Prompt and action schema](backend/openrouter.py)
4. **Score and replay.** The simulator compares generated Day 2 with observed Day 2. `group_loss` measures comment/reply reactions by cohort using author-weighted Jensen–Shannon divergence. `system_loss` averages reply-subtree and hourly reply-timing distances. Lower is better on both. The report also gives volume errors, calls by slot, quota forcing, and fallback counts. Replay checks the saved decisions and reconstructs the simulated timeline without running the LLM again. [Worked evaluation examples](metrics.md) · [Scoring](backend/metrics.py) · [Decision ledger](backend/trace.py)

## What changed in the follow-up

The original genetic router compared an absolute score with a threshold. When it reached the last slots with calls to spend, the global quota forced it to use them. The windowed router uses the same genetic score and reserves one call per block of slots. At two calls, it uses the first and second halves of the slot sequence. In each half it observes the first quarter of the scores, then ranks each new score against the scores seen in that half. The required rank decreases as the deadline approaches. If the call is still unused at the deadline, the router allocates it there. The four-call variant uses four blocks. The split is by slot index, so the windows can cover different amounts of clock time. [Router code](backend/policies.py) · [Paper protocol](3_gecco/draft_paper.tex)

In the Doomsday revisit, all six two-call windowed allocations were triggered by rank before their deadlines. The original router had five global quota-forced calls out of six. Windowed routing lowered both measured losses relative to the original router and made smaller gains over the entropy baseline. Those entropy-relative gains fell below the paper's joint-gain margin. The zero-LLM activity experiment changes how many slots the ABM can use. Its Day 1-conditioned volume rule is a separate intervention from the router.

## What the runner writes

| File in the output directory | Contents |
| --- | --- |
| `dataset.json` | Normalized input traces and event partitions. |
| `audit.json` | Source coverage, inclusion counts, authors per cohort, and eligibility per event. |
| `config.json` | Live-run model, schedules, budgets, metrics, and evaluation settings. |
| `frozen.json` | Selected routing arms and schedules, or the fitted slot plan in the activity experiment. |
| `main_test.json` | Intermediate follow-up output for the main two-call and zero-call panel. |
| `trace.sqlite` | Per-rollout schedule, routing decisions, model usage, and generated messages. |
| `report.json` | Final metrics, paired comparisons, and replay verification. |

Run this command from the repository root to inspect only the Doomsday rows for the two-call windowed router.

```sh
jq '.test.windowed_rank.rows[] | select(.event_id == "avengers-doomsday")
  | {seed, rollout_id, group_loss, system_loss, counts, routing}' \
  3_gecco/runs/routing-followup/report.json
```

Replace `ROLLOUT_ID` with a returned `rollout_id`. The command prints the generated posts in the rollout's `public` field.

```sh
python3 3_gecco/run.py replay 3_gecco/runs/routing-followup/trace.sqlite ROLLOUT_ID
```

## Research direction

Measure three effects independently. The **activation schedule** determines how many opportunities agents get and caps the number of messages they can publish. The **router** determines when a fixed LLM budget is used and how much of that budget is triggered by the score. The **optimizer** determines how the routing rule is selected. The next held-out comparison can retain fixed-cohort, entropy, and spread controls, record deadline and quota triggers, and test for meaningful gains on both fidelity measures with a validated reaction codebook. [GECCO draft PDF](3_gecco/draft_paper.pdf)
