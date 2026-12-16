# Independent verification of E_persona / E_random

Script: `reviews/verify.py` (CPU only; `python reviews/verify.py` prints every number below). Part A was written and run before opening the evaluation and selection scripts or their outputs. No labels were missing.

## Part A: claims

| Claim | Recomputed (Qwen / Gemma) | Verdict |
|---|---|---|
| E_persona negative share | 0.252 / 0.261; real 0.268; deedy8 0.084 / 0.053 | confirmed |
| JSD E_persona | 0.153 / 0.148 | confirmed |
| JSD E_random | 0.164 / 0.152 | confirmed |
| JSD deedy8 | 0.379 / 0.503 | confirmed |
| References | mean of other campaigns 0.159, uniform 0.154 | confirmed |
| Cross-model r, E_persona | 0.420 [0.36, 0.47]; Qwen labeller 0.255 [0.19, 0.32] | confirmed |
| Cross-model r, E_random | -0.001 [-0.07, 0.07]; Qwen labeller 0.032 [-0.04, 0.10] | confirmed |
| Negative share at 60+ | 42% / 42%; other age groups 16-22% / 17-21% | confirmed |
| E_random by age | 60+ 23% / 25%; others 21-32% / 26-32% | confirmed: no 60+ excess |

### JSD differences (5,000 bootstraps, people resampled within campaign, arms paired; percentile 95% CI)

| Difference | Qwen | Gemma |
|---|---|---|
| E_persona - E_random | -0.011 [-0.049, 0.026] | -0.004 [-0.041, 0.034] |
| E_persona - mean of others | -0.007 [-0.025, 0.027] | -0.011 [-0.031, 0.021] |
| E_persona - uniform | -0.002 [-0.020, 0.033] | -0.006 [-0.026, 0.026] |

**None is distinguishable from zero.** Resampling the real comments too, or using basic (reflected) intervals, does not change this. These intervals treat the five campaigns as fixed, so they say nothing about new campaigns.

With the Qwen labeller for both real and synthetic text (real negative share 0.484):

| Difference | Qwen | Gemma |
|---|---|---|
| E_persona - E_random | -0.013 [-0.048, 0.025] | +0.006 [-0.031, 0.044] |
| E_persona - mean of others (0.123) | **+0.037 [0.016, 0.071]** | **+0.046 [0.024, 0.080]** |
| E_persona - uniform (0.230) | -0.070 [-0.090, -0.036] | -0.060 [-0.083, -0.026] |

So E_persona is significantly *worse* than the mean-of-others reference under the labeller not used for selection. Part of this is a difference in labeller scale, because the quotas were set from Gemma labels.

## Part B: problems, ranked by how much they weaken the claim

1. **The result is largely built in.** Targets are persona-score ranks cut at fixed quotas, noise 0, then the draft whose label matches is selected.
   - Both arms use the same quotas, so "the mix is not hurt" follows from the design. The data only exclude harm above about 0.03 JSD.
   - The comment text adds nothing person-specific to sentiment. At a fixed draft slot, cross-model r is -0.02 to 0.11. Swapping Gemma's comments among people with the same target leaves r unchanged (0.42 to 0.42; Qwen labeller 0.255 to 0.23).
   - The comment r is therefore the appraisal-score r (0.54) passed through the selection rule.
2. **No evidence that the right people complain.** Real comments carry no age or other demographics. Agreement between two LLMs shows a reproducible reading of a profile, not a correct one. People aged 60+ are 31% of the sample and write 51-52% of the negative comments.
3. **No campaign-level signal.** Simulated negative shares are 0.22-0.28 everywhere; real shares are 0.12-0.39. The correlation across the five campaigns is -0.77 / -0.72, an artefact of leave-one-out quotas. Amendment 5c accepts flat shares.
4. **Circular labelling.** The Gemma ensemble sets the quotas, selects the drafts and scores them. The selected text carries its target label 86-88% of the time under Gemma and 74-75% under Qwen. r falls from 0.42 to 0.255. Qwen is not fully independent either: it wrote one of the two comment sets.
5. **Design choices made after seeing the test campaigns.** Amendments 4-5c are marked exploratory, and 5b and 5c followed results on the same five campaigns. No untouched campaign remains.
6. **Not purely Nemotron.** Gemma wrote all 800 Thai persona texts, including the Thai location, and both models read them. Only this Thai version was appraised, so Gemma's contribution cannot be separated from Nemotron's. Controlling for crude location flags changes r little (0.42 to 0.39).
7. **Demographic stereotype: partial explanation only** (table below).
8. **Copying: minor.** The filter rejects only exact strings. After removing punctuation and spaces, 18 of 800 Qwen E_persona comments (2.3%) equal one of their own exemplars, and 15 of 800 in E_random. Gemma: 0 in both.

### Cross-model r after removing demographics (E_persona)

| Removed | Gemma ensemble | Qwen labeller | Share of covariance removed |
|---|---|---|---|
| nothing | 0.420 | 0.255 | - |
| age group | 0.372 | 0.211 | 18% / 21% |
| age group + education + sex | 0.332 [0.27, 0.39] | 0.194 [0.12, 0.26] | 32% / 30% |
| the same, separately per campaign | 0.317 [0.25, 0.37] | 0.187 [0.12, 0.25] | 38% / 35% |

Age alone does not explain the agreement.

### Checked and not a problem

- **Direct leakage: none found.** Every exemplar comes from another campaign (76,800 per model checked). About 1% of exemplar strings also occur, as generic text, in the held-out campaign. Quotas use only the other four campaigns. The held-out campaign's persona scores are used for ranking, but not its comments or labels.
- **Shared exemplars do not inflate r.** The seeds omit the model name, so both models see identical exemplars for the same person and draft. However, r at a fixed draft slot is near zero, and the swap test above leaves r unchanged.
- **Shared labeller does not create r by itself:** E_random is near zero under both labellers.

## Wording the data support

"Ranking people by an LLM appraisal of their persona makes the choice of who complains reproducible across two models, with no detectable change in the overall mix compared with random assignment." They do not support claims that the personas identify who really complains, or that the mix beats trivial references.
