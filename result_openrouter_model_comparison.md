# DEEDY OpenRouter model comparison

Local Qwen with windowed rank had the lowest combined loss on both Doomsday and the four other discussions. GPT-6 Luna was the strongest hosted result on Doomsday. GLM 5.3 Flash came closest to Qwen on the four other topics and had better cohort loss there, with higher system loss and more fallbacks.

## Why the original run used Qwen

Qwen3-VL-2B-Instruct was the generative checkpoint already cached on the machine. The original experiment ran it locally on Apple MPS and used text prompts. DEEDY's routing and scoring tasks require an action type, a parent alias, and a short message. They use no images. The local Qwen scores provide a reference for this comparison.

## Matched protocol

The comparison evaluated the exact requested models through the project's OpenRouter key. Each model used the same 48 slots per day, seeds 17, 29, and 53, calibration ABM, and two Day 2 policies from the earlier follow-up. Entropy and windowed rank each used two LLM allocations per rollout. The five events were Doomsday, UnitedHealthcare, Pope Leo XIV, Jensen Huang, and Astra launch. Doomsday is reported separately. The four other discussions were already used in the earlier routing study, so this is an exploratory comparison on a shared panel.

| Requested model | OpenRouter endpoint | Reasoning | Temperature |
| --- | --- | --- | --- |
| [DeepSeek V4.1 Flash 1214](https://openrouter.ai/deepseek/deepseek-v4.1-flash-1214) | Fireworks | Off | 0 |
| [GLM 5.3 Flash](https://openrouter.ai/z-ai/glm-5.3-flash) | Z.AI FP8 | Minimal, as required by the endpoint | 0 |
| [GPT-6 Luna](https://openrouter.ai/openai/gpt-6-luna) | OpenAI | Off | Provider default |
| Saved Qwen3-VL-2B-Instruct | Local Apple MPS | Standard instruction decoding | Greedy |

Hosted calls used a shared 384-token completion cap to allow GLM's mandatory reasoning. The saved Qwen reference used 96 tokens. The prompts used the same action schema and parent rules. Requests included bounded public seed and generated-feed excerpts, which could include text reused from the calibration bank. The recorded Day 2 reference and CSV author ID fields stayed local. Each arm retained its configured call quota for both valid responses and ABM fallbacks.

Lower cohort and system losses indicate a closer match to the observed discussion. The combined loss averages those two endpoints. System loss includes reply-subtree structure and hourly reply timing. The model and router comparisons pair the same event and ABM seed and give each event equal weight. Provider, decoding settings, cost, and fallback behavior are part of the compared deployments.

## Results

Each Doomsday value averages three paired schedules. Each other-topics value averages the three schedules for each of four events, then averages those events equally.

| Model | Router | Doomsday cohort ↓ | Doomsday system ↓ | Doomsday combined ↓ | Other topics cohort ↓ | Other topics system ↓ | Other topics combined ↓ |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Local Qwen | Entropy | 0.0747 | 0.0951 | 0.0849 | 0.0968 | 0.1582 | 0.1275 |
| Local Qwen | Windowed rank | **0.0731** | **0.0860** | **0.0796** | 0.0915 | **0.1536** | **0.1225** |
| DeepSeek V4.1 Flash | Entropy | 0.0816 | 0.1014 | 0.0915 | 0.0937 | 0.1657 | 0.1297 |
| DeepSeek V4.1 Flash | Windowed rank | 0.0871 | 0.0962 | 0.0916 | 0.0915 | 0.1614 | 0.1265 |
| GLM 5.3 Flash | Entropy | 0.0931 | 0.0932 | 0.0931 | 0.0927 | 0.1584 | 0.1255 |
| GLM 5.3 Flash | Windowed rank | 0.0912 | 0.1057 | 0.0984 | **0.0877** | 0.1581 | 0.1229 |
| GPT-6 Luna | Entropy | 0.0830 | 0.1014 | 0.0922 | 0.0967 | 0.1653 | 0.1310 |
| GPT-6 Luna | Windowed rank | 0.0821 | 0.0962 | 0.0891 | 0.0892 | 0.1607 | 0.1249 |

- **Doomsday.** Luna with windowed rank had the lowest combined loss among the hosted settings (0.0891). Qwen with the same router scored 0.0796 and had lower loss on both endpoints.
- **Other topics.** GLM with windowed rank improved cohort loss by 0.0038 against Qwen with the same router. Its system loss increased by 0.0045. Its combined loss was 0.00035 higher. The closest hosted numerical result is too small a separation to rank general model quality.
- **Message volume.** DeepSeek with windowed rank had lower mean log volume error than Qwen on Doomsday (0.1247 versus 0.1596) and the other topics (0.8113 versus 0.8481). Its system loss was higher on both panels, so the volume improvement did not carry across all fidelity measures.
- **Call timing.** On the four other topics, windowed rank had lower mean cohort and system loss than entropy within each hosted model. On Doomsday, the routing effect varied by model. The four-topic within-model gains were below the paper's 0.02 meaningful-gain threshold on both endpoints, and the event sample limits statistical conclusions.

## Calls, cost, and replay

| Model | API calls | ABM fallbacks | Reported API cost |
| --- | ---: | ---: | ---: |
| DeepSeek V4.1 Flash | 60 | 0 | $0.00169 |
| GLM 5.3 Flash | 60 | 11 | $0.00464 |
| GPT-6 Luna | 60 | 0 | $0.00385 |

All 180 scored allocations reported the requested model and provider, and all 90 hosted rollouts and 8,640 decisions passed replay. GLM's 11 fallbacks were responses that failed the action JSON contract. All occurred on the four other topics. OpenRouter usage arrived without cost and token counts for those 11 responses. The API reported **$0.01018** for the other 169 calls. This total covers the scored benchmark.

## Reproduction

The runner loads `OPENROUTER_API_KEY` from the repository's `.env`. It plans 180 allocations and pins the three providers. The saved Qwen report and its normalized input are used to verify the reference.

```sh
SSL_CERT_FILE=/etc/ssl/cert.pem python3 3_gecco/run_model_comparison.py \
  --output 3_gecco/runs/openrouter-model-reproduction
```

[Runner](3_gecco/run_model_comparison.py) · [Generated report](3_gecco/runs/openrouter-model-comparison/report.json) · [Settings](3_gecco/runs/openrouter-model-comparison/config.json) · [Replay ledger](3_gecco/runs/openrouter-model-comparison/trace.sqlite) · [Saved Qwen follow-up](result_doomsday_followup.md)
