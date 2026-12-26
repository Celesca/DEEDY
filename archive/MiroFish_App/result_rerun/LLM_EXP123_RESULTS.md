# OpenRouter LLM pilot: Experiments 1--3

Models: `deepseek/deepseek-v4-flash-0731` and `qwen/qwen3.5-flash-02-23`. Each LLM row aggregates five campaigns and ten seeds (50 runs); each call requested 12 synthetic Thai reactions.

> Scope: sentiment is self-labeled by the generating model and compared with an all-comment aggregate target. There are no native-Thai human ratings or independent campaign holdouts, so these are pilot diagnostics rather than final validation.

## Experiment 1: grounding

| Condition | Model | Runs | Sentiment JSD | Thai ratio | Duplicate share | Schema valid | Mean cost/run |
|---|---|---:|---:|---:|---:|---:|---:|
| leaky_invalid_upper_bound | DeepSeek V4 Flash 0731 | 50 | 0.1840 | 0.9848 | 0.0017 | 1.0000 | $0.0002 |
| leaky_invalid_upper_bound | Qwen3.5 Flash | 50 | 0.2004 | 0.9788 | 0.0000 | 0.9933 | $0.0003 |
| seed_only | DeepSeek V4 Flash 0731 | 50 | 0.2439 | 0.9822 | 0.0000 | 0.9833 | $0.0001 |
| seed_only | Qwen3.5 Flash | 50 | 0.2464 | 0.9724 | 0.0000 | 0.9983 | $0.0002 |
| ungrounded | DeepSeek V4 Flash 0731 | 50 | 0.2663 | 0.9734 | 0.0000 | 0.9983 | $0.0001 |
| ungrounded | Qwen3.5 Flash | 50 | 0.2335 | 0.9376 | 0.0000 | 0.9983 | $0.0002 |

## Experiment 2: Thai prompt adaptation

| Condition | Model | Runs | Sentiment JSD | Thai ratio | Duplicate share | Schema valid | Mean cost/run |
|---|---|---:|---:|---:|---:|---:|---:|
| normalization_no_context | DeepSeek V4 Flash 0731 | 50 | 0.2518 | 0.9797 | 0.0000 | 0.9967 | $0.0001 |
| normalization_no_context | Qwen3.5 Flash | 50 | 0.2642 | 0.9476 | 0.0000 | 0.9817 | $0.0002 |
| thai_context_prompt | DeepSeek V4 Flash 0731 | 50 | 0.2439 | 0.9822 | 0.0000 | 0.9833 | $0.0001 |
| thai_context_prompt | Qwen3.5 Flash | 50 | 0.2464 | 0.9724 | 0.0000 | 0.9983 | $0.0002 |
| translated_unadapted | DeepSeek V4 Flash 0731 | 50 | 0.2535 | 0.9978 | 0.0000 | 1.0000 | $0.0001 |
| translated_unadapted | Qwen3.5 Flash | 50 | 0.2491 | 0.9977 | 0.0000 | 1.0000 | $0.0002 |

## Experiment 3: core model

| Condition | Model | Runs | Sentiment JSD | Thai ratio | Duplicate share | Schema valid | Mean cost/run |
|---|---|---:|---:|---:|---:|---:|---:|
| comparison_model | Qwen3.5 Flash | 50 | 0.2464 | 0.9724 | 0.0000 | 0.9983 | $0.0002 |
| deepseek_v4_flash | DeepSeek V4 Flash 0731 | 50 | 0.2439 | 0.9822 | 0.0000 | 0.9833 | $0.0001 |
| non_generative_uniform_abm | none | 50 | 0.2768 | -- | -- | 1.0000 | $0.0000 |

## Execution summary

- Unique OpenRouter calls: 500
- Failed calls: 0
- Recorded model cost: $0.0844
- Matched DeepSeek/Qwen pairs in Exp. 3: 50

## Measured interpretation

In Experiment 3, DeepSeek minus Qwen sentiment JSD was -0.0025 with an empirical 2.5--97.5% interval of -0.1878 to 0.1812. Because the interval spans zero, this pilot does not establish a fidelity advantage for either model.

- DeepSeek V4 Flash 0731: 250 calls, 2988/3000 requested samples returned, mean latency 30.73 s, cost $0.0293.
- Qwen3.5 Flash: 250 calls, 2990/3000 requested samples returned, mean latency 5.88 s, cost $0.0551.

The deliberately leaky Exp. 1 row is an invalid diagnostic bound and must never be reported as DEEDY performance. The non-generative ABM emits sentiment states only, so Thai-language and text-diversity cells are intentionally absent.
