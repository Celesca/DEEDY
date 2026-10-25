# GLM-5.3-Flash LLM-as-a-judge: Experiments 4--5

> One authentic same-campaign comment and one synthetic reaction were judged twice with reversed A/B order. The judge never received source identity, author data, URLs, aggregate sentiment targets, or campaign-level sentiment analyses.

## Global diagnostic

- Pairs: 800; judge calls: 1600
- Real-preferred share: 0.3150
- Synthetic-preferred share: 0.6831
- Tie share: 0.0019
- Simulated realism score (synthetic win + 0.5 tie): 0.6841
- Bootstrap 95% CI for simulated realism score: 0.6578 to 0.7113
- Reversed-order preference consistency: 0.7525
- Raw A-choice share among non-ties: 0.5423
- Recorded cost: $0.8145

## Global score comparison

| Dimension | Real mean | Synthetic mean | Synthetic-minus-real gap | Bootstrap 95% CI |
|---|---:|---:|---:|---:|
| Thai Naturalness | 3.8588 | 4.5125 | 0.6538 | [0.5294, 0.7794] |
| Campaign Relevance | 2.7313 | 4.7663 | 2.0350 | [1.9231, 2.1450] |
| Social Media Plausibility | 3.8131 | 4.3513 | 0.5381 | [0.4244, 0.6613] |
| Pragmatic Cultural Fit | 3.6650 | 4.5650 | 0.9000 | [0.7875, 1.0200] |
| Contextual Specificity | 1.9625 | 3.6906 | 1.7281 | [1.6006, 1.8450] |
| Unsupported Claim Risk | 1.9556 | 1.5900 | -0.3656 | [-0.4469, -0.2850] |

The judge-labeled real-comment sentiment distribution had JSD 0.0841 from the supplied aggregate reference; the synthetic distribution had JSD 0.2835.

## Experiment-condition summary

| Experiment | Generator | Feed | Network | Variant | Pairs | Real win | Synthetic win | Tie | Realism score | Thai gap | Plausibility gap | Unsupported-risk gap |
|---|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| exp4_social_mechanism | DeepSeek V4 Flash 0731 | chronological | matched_random | baseline | 50 | 0.3400 | 0.6600 | 0.0000 | 0.6600 | 0.4700 | 0.3600 | -0.2300 |
| exp4_social_mechanism | DeepSeek V4 Flash 0731 | chronological | post_affiliation_proxy | baseline | 50 | 0.3300 | 0.6700 | 0.0000 | 0.6700 | 0.3700 | 0.3900 | -0.4800 |
| exp4_social_mechanism | DeepSeek V4 Flash 0731 | interest | matched_random | baseline | 50 | 0.3000 | 0.7000 | 0.0000 | 0.7000 | 0.4700 | 0.4400 | -0.6400 |
| exp4_social_mechanism | DeepSeek V4 Flash 0731 | interest | post_affiliation_proxy | baseline | 50 | 0.3400 | 0.6600 | 0.0000 | 0.6600 | 0.3500 | 0.4600 | -0.1500 |
| exp4_social_mechanism | DeepSeek V4 Flash 0731 | popularity | matched_random | baseline | 50 | 0.3500 | 0.6500 | 0.0000 | 0.6500 | 0.5400 | 0.2800 | -0.1600 |
| exp4_social_mechanism | DeepSeek V4 Flash 0731 | popularity | post_affiliation_proxy | baseline | 50 | 0.3400 | 0.6600 | 0.0000 | 0.6600 | 0.4500 | 0.4600 | -0.1700 |
| exp4_social_mechanism | qwen/qwen3.5-flash-02-23 | chronological | matched_random | baseline | 50 | 0.3200 | 0.6800 | 0.0000 | 0.6800 | 1.0900 | 1.0100 | -0.5300 |
| exp4_social_mechanism | qwen/qwen3.5-flash-02-23 | chronological | post_affiliation_proxy | baseline | 50 | 0.3100 | 0.6900 | 0.0000 | 0.6900 | 0.6900 | 0.5200 | -0.2300 |
| exp4_social_mechanism | qwen/qwen3.5-flash-02-23 | interest | matched_random | baseline | 50 | 0.2700 | 0.7300 | 0.0000 | 0.7300 | 0.8800 | 0.6500 | -0.4800 |
| exp4_social_mechanism | qwen/qwen3.5-flash-02-23 | interest | post_affiliation_proxy | baseline | 50 | 0.2300 | 0.7700 | 0.0000 | 0.7700 | 0.9700 | 0.7200 | -0.2800 |
| exp4_social_mechanism | qwen/qwen3.5-flash-02-23 | popularity | matched_random | baseline | 50 | 0.4000 | 0.5900 | 0.0100 | 0.5950 | 0.2200 | 0.0900 | -0.1200 |
| exp4_social_mechanism | qwen/qwen3.5-flash-02-23 | popularity | post_affiliation_proxy | baseline | 50 | 0.4200 | 0.5800 | 0.0000 | 0.5800 | 0.5400 | 0.2300 | -0.2600 |
| exp5_application | DeepSeek V4 Flash 0731 | interest | post_affiliation_proxy | baseline | 50 | 0.2900 | 0.7000 | 0.0100 | 0.7050 | 0.8000 | 0.5800 | -0.3200 |
| exp5_application | DeepSeek V4 Flash 0731 | interest | post_affiliation_proxy | clarity_frame | 50 | 0.3100 | 0.6900 | 0.0000 | 0.6900 | 0.4700 | 0.4700 | -0.5000 |
| exp5_application | qwen/qwen3.5-flash-02-23 | interest | post_affiliation_proxy | baseline | 50 | 0.2900 | 0.7000 | 0.0100 | 0.7050 | 0.8900 | 0.7700 | -0.6400 |
| exp5_application | qwen/qwen3.5-flash-02-23 | interest | post_affiliation_proxy | clarity_frame | 50 | 0.2000 | 0.8000 | 0.0000 | 0.8000 | 1.2600 | 1.1800 | -0.6600 |

## Interpretation boundary

This is a single-model secondary diagnostic, not human ground truth. The rule-based ABM is excluded from text judging because it emits states rather than comments. Pairwise realism does not establish behavioral forecasting, message-treatment effects, or network/cascade fidelity. Native-Thai human ratings and judge-human agreement remain required.
