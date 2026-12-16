#!/bin/bash
# Download vLLM-ready weights. Usage: fetch_models.sh <repo> <dirname>
set -e
export HF_HUB_DISABLE_TELEMETRY=1
/root/wsp/.venv/bin/python - "$1" "/root/models/$2" <<'PY'
import sys
from huggingface_hub import snapshot_download
print(snapshot_download(sys.argv[1], local_dir=sys.argv[2], ignore_patterns=["*.gguf","*.pth"]))
PY
