for v in /root/wsp/.venv /root/venvs/qllm /root/venvs/sgl; do echo "== $v"; ls $v/lib/python3.12/site-packages | grep -iE "^(vllm|sglang|torch|transformers|xgrammar)-.*info"; done
du -sh /root/models/*; ls -d /root/wsp/* /root/qllm/* | head -40; ls /root/.cache/huggingface/hub 2>/dev/null; free -g | head -2
