# OpenRouter LLM pilot: Experiments 4--5

> The LLM saw frozen scenario facts and experimental mechanism conditions only. Authentic comments, sentiment ratios, and real-data summaries were withheld until scoring. Stated rationales are short observable explanations, not private chain-of-thought.

## Ground-truth scoring targets (scoring only)

| Campaign | Negative | Neutral | Positive |
|---|---:|---:|---:|
| KFC Bucket Ware | 0.232 | 0.439 | 0.330 |
| MK Buffet | 0.149 | 0.654 | 0.197 |
| Parameter Gelato | 0.460 | 0.364 | 0.176 |
| วิ่งแลกแว่น \| Top Charoen | 0.086 | 0.816 | 0.098 |
| ไทยช่วยไทยพลัส | 0.348 | 0.098 | 0.554 |

## Experiment 4: LLM cognitive-agent mechanism diagnostic

This prompt-level panel varies feed and network assumptions. It measures generated reaction/action differences and aggregate sentiment correspondence; it does not create a validated reply cascade.

| Model | Feed | Network | Runs | JSD | Visible action | Positive | Neutral | Negative |
|---|---|---|---:|---:|---:|---:|---:|---:|
| DeepSeek V4 Flash 0731 | chronological | matched_random | 50 | 0.4169 | 0.7725 | 0.4050 | 0.5875 | 0.0075 |
| DeepSeek V4 Flash 0731 | chronological | post_affiliation_proxy | 50 | 0.3894 | 0.7650 | 0.3950 | 0.5825 | 0.0225 |
| DeepSeek V4 Flash 0731 | interest | matched_random | 50 | 0.4158 | 0.7725 | 0.4000 | 0.5900 | 0.0100 |
| DeepSeek V4 Flash 0731 | interest | post_affiliation_proxy | 50 | 0.4193 | 0.7550 | 0.3950 | 0.6025 | 0.0025 |
| DeepSeek V4 Flash 0731 | popularity | matched_random | 50 | 0.4079 | 0.7600 | 0.3825 | 0.6025 | 0.0150 |
| DeepSeek V4 Flash 0731 | popularity | post_affiliation_proxy | 50 | 0.4181 | 0.7650 | 0.3850 | 0.6025 | 0.0125 |
| Qwen3.5 Flash | chronological | matched_random | 50 | 0.3382 | 0.7475 | 0.3950 | 0.5400 | 0.0650 |
| Qwen3.5 Flash | chronological | post_affiliation_proxy | 50 | 0.3449 | 0.7775 | 0.4050 | 0.5275 | 0.0675 |
| Qwen3.5 Flash | interest | matched_random | 50 | 0.3359 | 0.7775 | 0.3975 | 0.5300 | 0.0725 |
| Qwen3.5 Flash | interest | post_affiliation_proxy | 50 | 0.3671 | 0.7975 | 0.4275 | 0.5100 | 0.0625 |
| Qwen3.5 Flash | popularity | matched_random | 50 | 0.3771 | 0.7800 | 0.4300 | 0.5275 | 0.0425 |
| Qwen3.5 Flash | popularity | post_affiliation_proxy | 50 | 0.3662 | 0.7850 | 0.4275 | 0.5125 | 0.0600 |

## Experiment 5: baseline versus clarity frame

| Model | Variant | Runs | JSD | Visible action | Positive | Neutral | Negative |
|---|---|---:|---:|---:|---:|---:|---:|
| DeepSeek V4 Flash 0731 | baseline | 50 | 0.4074 | 0.7650 | 0.3850 | 0.6000 | 0.0150 |
| DeepSeek V4 Flash 0731 | clarity_frame | 50 | 0.3883 | 0.8025 | 0.3950 | 0.5850 | 0.0200 |
| Qwen3.5 Flash | baseline | 50 | 0.3502 | 0.7950 | 0.4000 | 0.5350 | 0.0650 |
| Qwen3.5 Flash | clarity_frame | 50 | 0.3921 | 0.8000 | 0.4325 | 0.5225 | 0.0450 |

### Campaign-level Experiment 5 correspondence

| Model | Campaign | Variant | JSD |
|---|---|---|---:|
| DeepSeek V4 Flash 0731 | KFC Bucket Ware | baseline | 0.3168 |
| DeepSeek V4 Flash 0731 | KFC Bucket Ware | clarity_frame | 0.3296 |
| DeepSeek V4 Flash 0731 | MK Buffet | baseline | 0.2885 |
| DeepSeek V4 Flash 0731 | MK Buffet | clarity_frame | 0.3458 |
| DeepSeek V4 Flash 0731 | Parameter Gelato | baseline | 0.5338 |
| DeepSeek V4 Flash 0731 | Parameter Gelato | clarity_frame | 0.4915 |
| DeepSeek V4 Flash 0731 | วิ่งแลกแว่น \| Top Charoen | baseline | 0.3433 |
| DeepSeek V4 Flash 0731 | วิ่งแลกแว่น \| Top Charoen | clarity_frame | 0.2869 |
| DeepSeek V4 Flash 0731 | ไทยช่วยไทยพลัส | baseline | 0.5545 |
| DeepSeek V4 Flash 0731 | ไทยช่วยไทยพลัส | clarity_frame | 0.4875 |
| Qwen3.5 Flash | KFC Bucket Ware | baseline | 0.2691 |
| Qwen3.5 Flash | KFC Bucket Ware | clarity_frame | 0.3153 |
| Qwen3.5 Flash | MK Buffet | baseline | 0.1847 |
| Qwen3.5 Flash | MK Buffet | clarity_frame | 0.3025 |
| Qwen3.5 Flash | Parameter Gelato | baseline | 0.4789 |
| Qwen3.5 Flash | Parameter Gelato | clarity_frame | 0.5428 |
| Qwen3.5 Flash | วิ่งแลกแว่น \| Top Charoen | baseline | 0.3215 |
| Qwen3.5 Flash | วิ่งแลกแว่น \| Top Charoen | clarity_frame | 0.3010 |
| Qwen3.5 Flash | ไทยช่วยไทยพลัส | baseline | 0.4969 |
| Qwen3.5 Flash | ไทยช่วยไทยพลัส | clarity_frame | 0.4987 |

### Paired clarity-frame effect

Across 100 matched model/campaign/seed pairs, clarity minus baseline JSD was 0.0114 (empirical 95% interval -0.2162 to 0.2573). Negative values mean the clarity frame moved generated sentiment closer to the real aggregate target.

## Execution summary

- Calls: 800
- Failed calls: 0
- Recorded cost: $0.2385
- Full generated texts, actions, narratives, and rationale summaries are stored in `llm_exp45_calls.jsonl`.

## Interpretation boundary

These results test prompt-conditioned cognitive-agent reactions. They do not establish observed network or cascade fidelity, and the all-comment aggregate target is not an independent campaign holdout. A lower JSD is therefore diagnostic correspondence, not proof of forecasting accuracy.
