#!/usr/bin/env bash
# P2-T01 smoke test: launch vLLM, wait for readiness, run one streaming
# completion, then stop the server. Writes server logs to /tmp/vllm-serve.log.
#
# The readiness probe uses /v1/models (returns 200 once the engine is ready).
# Override the endpoint if needed, e.g. for WSL2 mirrored networking:
#   BASE_URL=http://<wsl-ip>:8000 bash smoke-test.sh
set -euo pipefail

cd "$(dirname "$0")"

BASE_URL="${BASE_URL:-http://127.0.0.1:8000}"

echo "=== launching vLLM server ==="
nohup ./serve.sh > /tmp/vllm-serve.log 2>&1 &
SERVER_PID=$!
echo "server pid=$SERVER_PID"

cleanup() {
  echo "=== stopping server (pid=$SERVER_PID) ==="
  kill "$SERVER_PID" 2>/dev/null || true
}
trap cleanup EXIT

echo "=== waiting for readiness at $BASE_URL (up to 600s) ==="
READY=0
i=0
while [ "$i" -lt 120 ]; do
  if curl -sf "$BASE_URL/v1/models" >/dev/null 2>&1; then
    READY=1
    echo "ready after $((i * 5))s"
    break
  fi
  if ! kill -0 "$SERVER_PID" 2>/dev/null; then
    echo "SERVER EXITED EARLY"
    tail -50 /tmp/vllm-serve.log
    exit 1
  fi
  sleep 5
  i=$((i + 1))
done

if [ "$READY" != "1" ]; then
  echo "TIMEOUT waiting for readiness"
  tail -50 /tmp/vllm-serve.log
  exit 1
fi

echo "=== one streaming completion ==="
python3 client.py --base "$BASE_URL" --model Qwen/Qwen2.5-0.5B-Instruct

echo "=== SMOKE TEST DONE ==="
