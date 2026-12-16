#!/bin/bash
# Serve one model with vLLM on :8000. Usage: serve_vllm.sh <model_dir> <served_name> [extra vllm args]
set -e
export PATH=/root/wsp/.venv/bin:$PATH
M=$1; N=$2; shift 2
exec /root/wsp/.venv/bin/python -m vllm.entrypoints.openai.api_server \
  --model "/root/models/$M" --served-model-name "$N" --host 0.0.0.0 --port 8000 \
  --max-model-len 8192 --gpu-memory-utilization 0.78 --max-num-seqs 64 \
  --enable-prefix-caching "$@"
