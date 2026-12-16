<p align="center"><img src="3_nemotron_poc/figures/banner.png" alt="800 dots, one per simulated person, ordered from youngest to oldest and coloured by the mood of the comment each wrote. Negative comments cluster at the oldest end." width="100%"></p>

<p align="center">
<img alt="Personas: Nemotron-Personas-USA" src="https://img.shields.io/badge/personas-Nemotron--Personas--USA-E0602C">
<img alt="Models: Qwen3-8B and Gemma-3-12B" src="https://img.shields.io/badge/models-Qwen3--8B%20%7C%20Gemma--3--12B-2F6FD6">
<img alt="Serving: vLLM, local" src="https://img.shields.io/badge/serving-vLLM%2C%20local-131C33">
<img alt="Status: exploratory" src="https://img.shields.io/badge/status-exploratory-A3ACBA">
</p>

# DEEDY: persona-driven reactions

DEEDY simulates how Thai social media reacts to a campaign, using LLM agents. This branch changes who those agents are and how they decide to react.

DEEDY's simulated commenters were too nice: 5–8% of their comments were negative, against about 27% in the real ones. Giving them [Nemotron personas](https://huggingface.co/datasets/nvidia/Nemotron-Personas-USA) did not fix it, because the models barely used the persona when choosing a tone.

This branch adds one step. **Each person first judges the campaign, and that judgement decides the mood of their comment.**

| | DEEDY baseline | This work | Real comments |
|---|:---:|:---:|:---:|
| Negative comments | 5–8% | **25–26%** | 27% |
| Distance to the real mix (JSD, lower is better) | 0.38–0.50 | **0.15** | 0 |
| Two models agree on who complains (r) | not measured | **0.42** (random order: 0.00) | unknown |

> [!IMPORTANT]
> The negative share is **calibrated** on other campaigns, not predicted. The mix is no closer to reality than guessing one third each (JSD 0.15). What is new is *who* complains. See [what we can and cannot claim](#what-we-can-and-cannot-claim).

## Old pipeline and new pipeline

**DEEDY baseline:** the model is asked to be eight people at once, so its polite default takes over.

```mermaid
flowchart LR
  a1["8 fixed<br/>personas"] --> a2["One prompt writes<br/>all 8 agents"] --> a3["First answer<br/>is kept"] --> a4(["5–8% negative"])
  classDef old fill:#E6E9EF,stroke:#A3ACBA,color:#131C33
  classDef out fill:#E0602C,stroke:#E0602C,color:#131C33
  class a1,a2,a3 old
  class a4 out
```

**With appraisal:** each person's mood is settled before anything is written.

```mermaid
flowchart LR
  b1["<b>Persona</b><br/>800 Nemotron<br/>people"] --> b2["<b>Appraise</b><br/>score the campaign<br/>5 times each"] --> b3["<b>Rank</b><br/>least happy<br/>turn negative"] --> b4["<b>Draft</b><br/>8 comments<br/>each"] --> b5["<b>Select</b><br/>draft that fits<br/>the mood"] --> b6(["25–26% negative"])
  classDef new fill:#131C33,stroke:#131C33,color:#F6F7FA
  classDef out fill:#E0602C,stroke:#E0602C,color:#131C33
  class b1,b2,b3,b4,b5 new
  class b6 out
```

The share of each mood and the style samples come only from the **other four campaigns**. Comments from the campaign under test never enter a prompt.

<details>
<summary><b>One person, followed through the steps</b></summary>

| Step | Example: "run for free glasses" campaign, Qwen3-8B |
|---|---|
| Persona | Man, 74, not in the workforce, high-school education |
| Appraise | Relevance 2.0, value 1.8, trust 2.8, access difficulty 3.6 (1 to 5) |
| Rank | 3rd least favourable of 160 people, so his mood is negative |
| Draft | Reason from his own appraisal: has to run or walk a distance |
| Select | วิ่งเป็นระยะทาง ไม่ไหวนะครับ… ("Running that distance? I can't manage it…") |

</details>

## Results

<img src="3_nemotron_poc/figures/versions.png" alt="Negative share for five versions: baseline 8 and 5 percent, Nemotron swap 3 and 5, mood plus style 40 and 44, calibrated 27 and 28, appraised 25 and 26, against 27 percent in real comments." width="100%">

<img src="3_nemotron_poc/figures/who_complains.png" alt="Left: agreement between two models rises from 0.04 to 0.42. Middle: personas aged 60 and over are negative 42 percent of the time. Right: simulated campaigns stay near 22 to 28 percent while real ones range from 12 to 39 percent." width="100%">

## What we can and cannot claim

| | Claim | Evidence |
|:---:|---|---|
| ✅ | Negative comments return | 5–8% to 25–26%, real 27% |
| ✅ | Personas decide who complains, by design, and two models agree on it | r = 0.42, 95% CI 0.36–0.47. With a second labeller: 0.25, 0.19–0.32 |
| ✅ | It is more than basic demographics | r = 0.33 after removing age group, education and sex |
| ✅ | The overall mix is kept | No detectable change from a random order |
| ❌ | The mix beats a simple guess | No significant difference; worse than the mean of the other campaigns under the second labeller |
| ❌ | The right people complain | Real comments carry no age or job, so this is untested. The 60+ pattern may partly be a stereotype |
| ❌ | It knows which campaign gets backlash | Every campaign gets nearly the same mix by design |
| ❌ | Comments pass as real | A classifier separates them, AUC 0.94–0.96 |

**Read before citing**

- Everything after Amendment 1 in [`DESIGN.md`](3_nemotron_poc/DESIGN.md) is exploratory. The method was tuned on the same five campaigns it is scored on.
- All sentiment labels come from LLMs, and so does the 150-comment check of them. **A person still has to check the labels.**
- Our labels put real campaigns at 12–39% negative. Other labels of the same comments in this project differ, so compare shares only within one labeller.
- The personas are American. The Thai versions were adapted by Gemma-3-12B, so the signal is not purely Nemotron's.
- The models sometimes repeat a style sample word for word. Those texts are withheld from the public files (`copied: true`); their labels are kept.
- The new pipeline writes comments only. It does not model likes, shares or silence.

The headline numbers were recomputed from the raw files with separate code: [`reviews/verification.md`](3_nemotron_poc/reviews/verification.md).

## Next: an English test on new campaigns

```mermaid
flowchart LR
  A["Freeze<br/>the method"]:::done --> B["Lock the plan<br/>10 US ads, 1,600 new people"]:::done --> C["Baselines and<br/>appraisals<br/>(Qwen done, Gemma running)"]:::wait --> D["Collect real<br/>English comments"]:::wait --> E["Write and score<br/>once"]:::todo
  F["20,000 labelled<br/>drafts"]:::done --> G["MAP-Elites<br/>prototype"]:::todo --> H["GECCO 2027"]:::goal
  E --> H
  classDef done fill:#E3ECFB,stroke:#2F6FD6,color:#131C33
  classDef wait fill:#FBE9E1,stroke:#E0602C,color:#131C33,stroke-dasharray:5 4
  classDef todo fill:#FDFDFE,stroke:#A3ACBA,color:#131C33
  classDef goal fill:#131C33,stroke:#131C33,color:#F6F7FA
```

Blue is done, orange is in progress or waiting for data, white has not started. The plan in [`en/PLAN.md`](3_nemotron_poc/en/PLAN.md) was fixed before any English comment was collected, and [`en/LOCK.txt`](3_nemotron_poc/en/LOCK.txt) holds the file hashes. The project's English Bluesky dataset (branch `gecco/evo-calibration`) has seven brand topics and is another possible test set.

## For the team

| If you work on | Start here |
|---|---|
| Quality-diversity, mode collapse | [`results/public/drafts.jsonl.gz`](3_nemotron_poc/results/public/): 20,000 drafts with mood, person and three sentiment labels |
| Multi-objective calibration | Negative gap and JSD move together (r = 0.85 across our 41 arm and model pairs). Pair JSD with diversity or coverage instead |
| Public tier | [`data/personas.jsonl`](3_nemotron_poc/data/personas.jsonl) can replace random seeds as the population |
| Datasets | Respondents with a known age or job would let us test whether the right people complain |

## Run it

The figures need only the files in this repository:

```sh
cd 3_nemotron_poc
pip install numpy matplotlib
python scripts/make_figures.py
```

The full pipeline needs a GPU with 16 GB, vLLM in WSL, and both models. Run these from `3_nemotron_poc` too:

```sh
bash scripts/with_model.sh qwen  "python scripts/run_bridge.py qwen3-8b && python scripts/run_bridge2.py qwen3-8b"
bash scripts/with_model.sh gemma "python scripts/run_bridge.py gemma3-12b && python scripts/run_bridge2.py gemma3-12b"
# label with scripts/label_text.py (gemma3-12b, gemma3-12b@v2, qwen3-8b), then
python scripts/final_select.py      # arms E_persona and E_random
python scripts/evaluate_real.py     # results/goal_metrics.csv
```

The original Experiments 4 and 5 run from the repository root:

```sh
python3 MiroFish_App/experiments/run_llm_exp45.py \
  --scenarios MiroFish_App/experiments/exp45_scenarios.json \
  --summary 1_data-prep/apify/data/campaign_sentiment_summary.csv \
  --output MiroFish_App/result
```

## Repository

| Path | Contents |
|---|---|
| [`1_data-prep/`](1_data-prep/) | Comment collection, cleaning and sentiment labels |
| [`2_mirofish/`](2_mirofish/) | Earlier MiroFish fork |
| [`MiroFish_App/`](MiroFish_App/) | The DEEDY application and its experiments |
| [`paper_plan/`](paper_plan/) | Paper drafts |
| [`3_nemotron_poc/`](3_nemotron_poc/) | **The persona work described on this page** |

<details>
<summary><b>What is in <code>3_nemotron_poc</code></b></summary>

| Path | Contents |
|---|---|
| [`DESIGN.md`](3_nemotron_poc/DESIGN.md) | Design and every amendment, in order (Thai) |
| [`STATUS.md`](3_nemotron_poc/STATUS.md) | Working notes and cautions (Thai) |
| [`scripts/`](3_nemotron_poc/scripts/) | Personas, generation, labelling, selection, evaluation, figures. `evaluate.py` and `eval_stats.py` predate Amendment 1 and are kept for the record |
| [`data/`](3_nemotron_poc/data/) | 800 sampled adults with English and Thai descriptions |
| [`results/`](3_nemotron_poc/results/) | Metrics and appraisals; `public/` has simulated comments with labels |
| [`en/`](3_nemotron_poc/en/) | The locked English test |
| [`reviews/`](3_nemotron_poc/reviews/) | Design review and independent recomputation |
| [`tests/`](3_nemotron_poc/tests/) | Tests for the panel runner |

Raw runs, real comments and the Nemotron files are not committed.

</details>

## Data credit

Personas are sampled from [Nemotron-Personas-USA](https://huggingface.co/datasets/nvidia/Nemotron-Personas-USA) by NVIDIA, licensed [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). We kept adults only, shortened each record to one line, and added Thai adaptations. The people are synthetic.
