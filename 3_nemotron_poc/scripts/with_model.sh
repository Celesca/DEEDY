# with_model.sh qwen|gemma <command...> : serve, run, stop. Run from Git Bash in 3_nemotron_poc
export PYTHONIOENCODING=utf-8 MSYS_NO_PATHCONV=1; S="/mnt$(cd "$(dirname "$0")" && pwd)/serve_vllm.sh"; w=$1; shift
if [ $w = qwen ]; then N=qwen3-8b; (wsl -d Ubuntu-24.04 -- bash $S Qwen3-8B-AWQ $N > results/vllm_qwen.log 2>&1) & else N=gemma3-12b; (wsl -d Ubuntu-24.04 -- bash $S gemma-3-12b-w4a16 $N --limit-mm-per-prompt '{"image":0}' > results/vllm_gemma.log 2>&1) & fi
for i in $(seq 1 60); do curl -sf localhost:8000/v1/models | grep -q $N && break; sleep 4; done
bash -c "$*"; wsl -d Ubuntu-24.04 -- pkill -f "served-model-name $N"; sleep 8
