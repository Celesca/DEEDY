# Interfaces (read DESIGN.md first)
Root = this folder. Windows Python 3.12 `python` (has pandas, pyarrow, polars, numpy, scipy, sklearn, torch cu128, sentence-transformers, pythainlp, matplotlib). Set PYTHONIOENCODING=utf-8. Repo code imported with sys.path += ../MiroFish_App (experiments.run_llm_exp45, run_llm_judge_exp45). Never modify anything outside 3_nemotron_poc. No git commits. No pip installs into WSL venvs.
GPU: the lead alone starts/stops servers. An OpenAI-compatible vLLM server is (sometimes) at http://localhost:8000/v1; served name `qwen3-8b` or `gemma3-12b`. Use it only for small smoke tests (<20 requests). Do not load models on the GPU; use CPU for tests.

## data/personas.jsonl  (800 rows, owner: data agent)
{"idx":0-799,"campaign_index":0-4 (order in exp45_scenarios.json),"seed":1-20,"slot":0-7,"uuid","sex","age","marital_status","education_level","occupation","city","state","persona_raw","render":{"us":str,"demo":str,"th":str|null}}
idx = campaign_index*160 + (seed-1)*8 + slot. Renders are single-line. `th` is filled by scripts/localize_personas.py (LLM, blind to campaigns).

## results/calls_<model>.jsonl  (owner: runner)
One line per call: {"job_key","status":"ok"|"error","arm","model","campaign","campaign_index","seed","panel_size","attempts","attempt_errors":[...],"request_seed","prompt_sha256","latency_seconds","prompt_tokens","completion_tokens","agents":[{repo parse_agents fields + "slot","persona_given","attitude":null|"skeptical"|"indifferent"|"favourable"}]}
Resumable: last line per job_key wins.

## results/labels.jsonl  (owner: eval; text sentiment by one labeller)
{"source":"real"|"synthetic","campaign","arm"|null,"model"|null,"text_sha256","labeller","sentiment"}

## results/metrics.json, results/*.csv, figures/*.png (owner: eval)
