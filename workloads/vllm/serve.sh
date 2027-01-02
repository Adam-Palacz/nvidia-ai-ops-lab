#!/usr/bin/env bash
# Launch vLLM serving Qwen2.5-0.5B-Instruct for the P2-T01 smoke test.
# Pinned model revision, dtype and context limit. See README.md.
set -euo pipefail

VLLM_BIN="${VLLM_BIN:-/home/adamp/vllm-env/bin/vllm}"
MODEL="Qwen/Qwen2.5-0.5B-Instruct"
REVISION="7ae557604adf67be50417f59c2c2f167def9a775"

exec "$VLLM_BIN" serve "$MODEL" \
  --revision "$REVISION" \
  --dtype bfloat16 \
  --max-model-len 1024 \
  --gpu-memory-utilization 0.9 \
  --host 0.0.0.0 \
  --port 8000 \
  "$@"
