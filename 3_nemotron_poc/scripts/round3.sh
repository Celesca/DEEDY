# run from Git Bash in 3_nemotron_poc
export PYTHONIOENCODING=utf-8 HF_HUB_DISABLE_IMPLICIT_TOKEN=1 TF_ENABLE_ONEDNN_OPTS=0 MSYS_NO_PATHCONV=1
S="/mnt$(cd "$(dirname "$0")" && pwd)/serve_vllm.sh"
up(){ for i in $(seq 1 80); do curl -sf localhost:8000/v1/models >/dev/null && return; sleep 5; done; }
(wsl -d Ubuntu-24.04 -- bash $S Qwen3-8B-AWQ qwen3-8b > results/vllm_qwen.log 2>&1) & up
python scripts/run_real.py --model qwen3-8b --pool
wsl -d Ubuntu-24.04 -- pkill -f "served-model-name qwen3-8b"; sleep 12
(wsl -d Ubuntu-24.04 -- bash $S gemma-3-12b-w4a16 gemma3-12b --limit-mm-per-prompt '{"image":0}' > results/vllm_gemma.log 2>&1) & up
python scripts/run_real.py --model gemma3-12b --pool
python scripts/label_text.py --model gemma3-12b; python scripts/label_text.py --model gemma3-12b@v2
wsl -d Ubuntu-24.04 -- pkill -f "served-model-name gemma3-12b"; sleep 12
python scripts/calibrate.py
python scripts/evaluate_real.py > results/goal_metrics.txt 2> results/goal_metrics.err; echo ROUND3_DONE
