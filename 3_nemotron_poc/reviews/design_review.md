# Adversarial review of DESIGN.md (before any Nemotron arm is run)

Reviewer: LLM agent, 2026-12-16. Read-only on the repo. Nothing was run on the GPU or on localhost:8000.
JSD below is always the repo's `js_distance` (square root, base 2), pooled per campaign, then averaged over the 5 campaigns.

**Bottom line.** The generation side is mostly well built. The scoring side is not ready: the target does not describe 1,000 comments per campaign, and the planned pass mark for H2 can be beaten by a constant that knows nothing about any campaign. As written, the likely outcome is "attitude arms win", and that result would be true by construction.

---

## A. Must change before running

### 1. The ground truth is about 80 comments per campaign, scaled to 1,000, and it disagrees with a second labelling

**Code.** `1_data-prep/apify/llm_prelabel.py`: `process_topic_analysis(..., max_sample_comments=80)` takes `raw_comments[:80]`, the first 80 in file order and not a random sample. `calculate_sentiment_counts` then multiplies the counts up to 1,000. `main()` calls it with the default.

**Arithmetic.** I searched for the labelled N that reproduces the published counts through that function:

| Campaign | Published neg/neu/pos | Fits N | Counts |
|---|---|---|---|
| Gelato | 362/476/162 | 80 (only N <= 100) | 29/38/13 |
| KFC | 49/309/642 | 81 (only N <= 100) | 4/25/52 |
| MK | 136/444/420 | 81 (88 also fits) | 11/36/34 |
| Top Charoen | 50/700/250 | 80 (20, 40, 60, 100 also fit) | 4/56/20 |
| Thai Chuai Thai | 175/275/550 | 80 (40 also fits) | 14/22/44 |

81 suggests the synthesis model returned one extra item. The per-comment labels were not saved, so this is inferred from code plus arithmetic, not observed directly. It explains the "rounded" ratios.

**The first 80 are not representative.** In 4 of 5 campaigns they come from a single post (KFC: three posts).

| Regex count | First 80 | All 1,000 |
|---|---|---|
| Gelato: saliva/mask joke | 25% (20) | 4.0% (40), so 2.2% of the other 920 |
| KFC: emoji or symbols only | 57.5% | 11.0% |
| KFC: friend tag only | 1.3% | 20.0% |
| MK: friend tag only | 1.3% | 33.2% |
| Top Charoen: friend tag only | 0% | 19.7% |
| Thai Chuai Thai: co-pay ratio debate (60:40, 50:50, ...) | 54% (43) | 24.7% |

Tags are detected by Latin-script names, so Thai-script tags are missed and tag shares are underestimates.

**Independent relabelling already in the repo.** `llm_judge_exp45_pairs.jsonl` holds GLM sentiment for a seeded random sample of the full 1,000 (n = 140-155 per campaign):

| Campaign | Published | GLM, random sample | JSD | Sampling noise, 95th pct |
|---|---|---|---|---|
| Gelato | .362/.476/.162 | .274/.381/.345 | 0.181 | 0.146 |
| KFC | .049/.309/.642 | .180/.496/.324 | 0.288 | 0.146 |
| MK | .136/.444/.420 | .091/.587/.322 | 0.123 | 0.145 |
| Top Charoen | .050/.700/.250 | .074/.732/.194 | 0.068 | 0.140 |
| Thai Chuai Thai | .175/.275/.550 | .343/.271/.386 | 0.174 | 0.144 |

Three of five exceed what sampling alone would give. KFC and Thai Chuai Thai change character. Labeller and sample both differ, so I cannot say how much each contributes. The paper's 0.077 for real comments pools the campaigns, which hides this.

**Why it threatens the conclusion.** Changing only the target moves the 1/3 guess from 0.259 to 0.187, a shift of 0.07. Arm differences are likely to be of that size. The seed bootstrap treats the target as exact.

**Fix.** Label all 5,000 comments with the labeller already planned for the instrument-matched metric, and make that target primary. Keep the published ratios as a secondary replication target. Hand-label about 150 comments (30 per campaign) and report agreement. Do not use the generator model as the only labeller. Resample real comments as well as seeds in the bootstrap. Call a result "better" only if the sign holds on both targets.

### 2. The pass mark for H2 can be beaten without any campaign information

| Predictor | Published target | GLM target |
|---|---|---|
| 1/3 guess (the design's bar) | 0.259 | 0.187 |
| Mean of the other campaigns (LOO) | 0.222 | 0.166 |
| Constant .17/.57/.27 (see below) | 0.222 | 0.149 |
| Best possible constant (.14/.44/.42, fitted to the target) | 0.174 | not computed |
| Existing Qwen baseline | 0.328 | 0.327 |
| Existing DeepSeek baseline | 0.286 | 0.292 |

The third row is the uniform attitude draw with an assumed response: sceptics 50% negative / 50% neutral, indifferent all neutral, favourable 80% positive / 20% neutral. It uses no LLM, persona or campaign. With only 30% of sceptics negative (and 10% of the indifferent positive) it still scores 0.218 on the published target. Because the baseline produces 0% negative, almost any injected negativity wins.

**There is no campaign signal in the current baseline.** Scoring each campaign's Qwen panel against the wrong campaign's target, over all 120 assignments, gives 0.332 on average against 0.328 when matched; 30% of assignments do at least as well as the correct one. DeepSeek: 0.286 against 0.286, 47%.

**Fix (no new generation except one arm).**
- Add arm `none_att`: generic user plus the same attitude draw. If `nemo_*_att` does not beat it, persona adds nothing.
- Report the attitude-to-sentiment table per arm, and the LLM-free mixture as a reference line.
- Add the campaign-permutation score to every arm.
- Require the best arm to beat LOO, not only 1/3. "Best of 8 arms" is also a selected minimum, so name the H2 arm in advance (`nemo_th_att`).
- Reword H2: a main effect of attitude is a manipulation check. "Improves the simulation" needs campaign-specific gain.

### 3. Self-declared sentiment of a panel with silent agents is not commenters' sentiment

- In the 400 Exp 5 baseline agents, all 102 silent Qwen agents and all 89 silent DeepSeek agents are "neutral". Silence adds neutral mass mechanically.
- Only 150 of 400 Qwen agents and 197 of 400 DeepSeek agents chose comment or reply.
- Scoring those agents alone moves Qwen from 0.328 to 0.392 and DeepSeek from 0.286 to 0.319. Thai Chuai Thai on Qwen moves from 0.421 to 0.581.
- Silence is written into the old personas. Persona 8 says the user "reads without commenting" and is silent in 100% (Qwen) and 98% (DeepSeek) of appearances; persona 6 in 82% and 48%. Nemotron personas carry no such instruction, so `nemo_us` can change JSD through action mix alone.

**Fix.** Primary metric: labelled sentiment of visible comment/reply text against labelled real text. Keep the all-agent self-declared score as the repo-comparable secondary. Arms will have different numbers of comments and JSD is biased upward at small n, so subsample to equal n per campaign. Report silence share next to every sentiment result.

### 4. H1 (`nemo_us - deedy8`) changes at least five things at once

| | deedy8 | nemo_us |
|---|---|---|
| Distinct people per campaign | 8, repeated in all 20 seeds | 160 |
| Language | Thai | English |
| Length | about 50 characters | `persona` field median 245 characters; other narrative fields 300-700 each |
| Country | Thai | US |
| Content | consumer attitude and platform habit stated | biography; 3.6% of `persona` texts mention sceptic/cynic/distrust/pessimist/complain words |

`nemo_demo` and `nemo_th` address length, language and country. Nothing isolates persona count. This matters because the old personas nearly fix the answer: in Qwen the creator persona is positive 97% of the time, the lurker 0%.

**Fix.** Add `nemo_us_8`: 8 Nemotron people reused across all 20 seeds. `nemo_us_8 - deedy8` is the source effect and `nemo_us - nemo_us_8` is the count effect. State in DESIGN.md which Nemotron field is rendered and the age filter: 22% of a 20,000-row sample is under 18. If no arm is added, word H1 as "replacing the whole persona package", with no claim about Nemotron's richness.

### 5. Gelato's negatives are mostly about a video the agents are never told about

I read the comments and coded them myself (one coder, LLM, so treat as approximate).

- **First 80 comments** (the actual target sample): I judge 31 negative, close to the published 29. Of these, 20 are about the presenter's saliva or missing mask, 5 about his naming, language or sales talk, and 6 about price, cup size or "just ordinary ice cream". So 25 of 31 (81%) cannot be derived from the scenario.
- **GLM-negative comments from the random sample** (52 distinct): about 39 (75%) concern his no-filming rule, his eating instructions, a paid review contest, or are off-topic. About 13 (25%) are price or pretension, counted generously.

The scenario describes a shop and six flavours. It mentions no video, presenter or contest. Gelato is also the largest term in the existing Qwen score (0.469, or 29% of the total), so it has the most room to reward generic negativity.

This is not true of all campaigns. KFC negatives are mainly "only three branches" and MK and Top Charoen negatives include extra charges, which the scenarios hint at. Thai Chuai Thai negatives are largely about the government and public debt, which a model could infer from general knowledge.

**Fix.** Report every headline with and without Gelato, and do not describe matching its negative share as "recovering" public criticism. Optional exploratory arm: add a description of the post itself (a presenter video, its claims and rules), written from the post and never from the comments.

---

## B. Caveats (state them; they do not block the run)

### 6. Eight agents in one call

Between-call variance of the positive share, relative to eight independent draws with the same persona-specific rates: Qwen 0.36-0.76, DeepSeek 0.68-1.04. So joint generation does suppress variation in Qwen, the main model, and hardly in DeepSeek. It affects all arms, so it does not favour one, but it can mask a variety gain from 160 distinct people. Cheap check: rerun `deedy8` and `nemo_us` on Qwen with one agent per call for one or two campaigns. Until then, limit H3 to "within the 8-per-call format".

I also checked whether the example in the system prompt is copied. It is not a problem in Qwen (narrative "conditions" 0%); in DeepSeek, which is not used here, it is 11%.

### 7. Others
- **Five campaigns.** Already acknowledged. "4 of 5 in the same direction" is a reasonable consistency check but not a test: with no effect it happens with probability 6/32 = 19% in one named direction.
- **Retries and truncation.** The model must echo the `persona` string. Long English personas lengthen the output (existing Qwen maximum 1,524 tokens; cap 2,400), and failed calls are resampled. Report retries and truncations by arm, or have agents return only the id.
- **Realism metrics.** Real comments have a median of 23 characters; Qwen's have 44. A classifier two-sample test will mostly detect length and tags. Report it with a length-only baseline.
- **Diversity.** Higher Vendi or distinct-n from US personas can come from American content. Read it together with the leakage metric already planned.

---

## C. Sound as designed (no objection)

- Same people across `nemo_us`, `nemo_demo` and `nemo_th`, and the same attitude draws across arms: a proper paired design.
- Pooling agents before computing JSD. A perfect panel of 160 would score about 0.04, so the metric has room.
- Uniform attitudes that are not tuned to the target. The problem is the benchmark and the interpretation, not leakage.
- Keeping the `deedy8` prompt identical to the repo, using a second model family, locking the rules first, and stating that US personas do not represent Thais.
- Equal text counts for diversity metrics.

---

## D. Literature check (only pages I opened)

For items marked (abstract) I read only the arXiv abstract page. All were read through a page-summarising tool, so check exact figures before citing.

- **Li et al., "LLM Generated Persona is a Promise with a Catch"** (https://arxiv.org/html/2503.16527). Election and opinion simulations drift further from reality as more persona content is LLM-written. Descriptive personas are the most positive in sentiment, and hardship is largely absent. Models tested include Nemotron 70B (a model, not this dataset). This is the most relevant warning for `nemo_us`: the prior is not that richer is better.
- **Hu and Collier, "Quantifying the Persona Effect in LLM Simulations"** (https://arxiv.org/abs/2402.10811, abstract). Persona variables explain under 10% of annotation variance in existing subjective NLP datasets; persona prompting gives modest gains.
- **Qin et al., "Restoring Heterogeneity in LLM-based Social Simulation"** (https://arxiv.org/html/2604.06663v1). More identifiers do not consistently help: 15 beat both 5 and 59 on distributional fit. Survey items, US climate opinion.
- **Lutz et al., "The Prompt Makes the Person(a)"** (https://arxiv.org/abs/2507.16076, abstract). The format of demographic prompting changes the outcome, so rendering is itself a treatment.
- **Schwager et al., Conditioned Comment Prediction** (https://arxiv.org/abs/2602.22752, abstract). Tests 8B models including Qwen3 on comment prediction; recommends authentic behavioural traces over descriptive personas.
- **Buitrago Lopez et al., reactions to Spanish news** (https://arxiv.org/html/2605.28598). With profile conditioning, Qwen3 was 63.5% positive where real replies were 62.6% negative. Sentiment priors differ by model, which supports using two model families. The study has no no-persona ablation.
- **Bian et al., "Social Simulations with LLM Risk Utopian Illusion"** (https://arxiv.org/abs/2510.21180, abstract). Reports positivity bias in multi-agent chat across eight models.
- **Nemotron-Personas-USA dataset card** (https://huggingface.co/datasets/nvidia/Nemotron-Personas-USA). Synthetic; built with a probabilistic graphical model plus an LLM (gpt-oss-120b in v1.1); includes minors. I found no claim on the card that it improves opinion simulation, but part of the page was cut off.

I found no study that evaluates Nemotron-Personas for comment or opinion simulation; the search was short.

---

## E. Minimal change list

1. Relabel all 5,000 real comments; new primary target; published target becomes secondary; resample real comments in the bootstrap.
2. Primary metric on visible comment/reply text only, at equal n.
3. Add arms `none_att` and `nemo_us_8` (100 calls each per model).
4. Add the campaign-permutation score, LLM-free mixture and LOO bar; name the H2 arm in advance.
5. Report with and without Gelato.
6. Record these in DESIGN.md before the first Nemotron call.

Wording that would be safe if the attitude arms win and the new controls do not: "Assigning attitudes at random restores negative comments that the model otherwise never writes. It does not show that the simulation predicts which campaigns attract criticism."
