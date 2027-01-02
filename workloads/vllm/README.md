# vLLM smoke test (P2-T01)

Reproduces **one successful streaming completion** on the Legion RTX 5070 as the
first vLLM serving slice. This is the P2-T01 / NV-007 milestone; the 100-request
benchmark (P2-T02/P2-T03) follows later.

## Pinned versions

| Component | Pin |
|---|---|
| Model | `Qwen/Qwen2.5-0.5B-Instruct` @ `7ae557604adf67be50417f59c2c2f167def9a775` |
| Tokenizer | Same HF revision `7ae557604adf67be50417f59c2c2f167def9a775` (loaded with model) |
| dtype | `bfloat16` |
| vLLM | `0.36.0` |
| torch | `2.14.0+cu130` |
| Context limit | `1024` tokens |
| GPU | NVIDIA GeForce RTX 5070 Laptop GPU, 8151 MiB VRAM |
| Driver / CUDA | `617.71` (CUDA 13.4 UMD), Blackwell `sm_120` |

## Launch

```bash
/home/adamp/vllm-env/bin/vllm serve Qwen/Qwen2.5-0.5B-Instruct \
  --revision 7ae557604adf67be50417f59c2c2f167def9a775 \
  --dtype bfloat16 \
  --max-model-len 1024 \
  --gpu-memory-utilization 0.9 \
  --host 0.0.0.0 --port 8000
```

Or run `./serve.sh`. The server binds `0.0.0.0`.

## Client (one streaming completion)

```bash
python3 client.py --base http://localhost:8000 --model Qwen/Qwen2.5-0.5B-Instruct
```

## Unit tests (CPU-only)

Validates SSE parsing, request payload fields, percentile math, warmup
exclusion, output tokens/s calculation, and error handling against local mock
HTTP servers (no GPU or vLLM process required):

```bash
python3 -m unittest discover -s workloads/vllm -v
```

## Benchmark (P2-T02)

Runs 10 warmup requests (excluded from timings) followed by 3 repetitions of
100 streaming requests at concurrency 1 and concurrency 4 (`temperature=0.0`,
`max_tokens=64`, `ignore_eos=True`, `stream_options={"include_usage": true}`).

Launch vLLM with an explicit, fixed cache policy (`--no-enable-prefix-caching`;
pass `--port 8002` if port `8000` is occupied on the Windows host under WSL2
mirrored networking):

```bash
bash workloads/vllm/serve.sh --no-enable-prefix-caching --port 8002
```

Run the benchmark client and save per-run metrics to JSON:

```bash
WSL_IP=$(tailscale ip -4 | head -n 1)
python3 workloads/vllm/benchmark.py \
  --base "http://${WSL_IP}:8002" \
  --warmup 10 \
  --requests 100 \
  --concurrencies 1 4 \
  --repetitions 3 \
  --output workloads/vllm/results/p2-t02-20270102.json
```

Raw per-run output from the `2027-01-02` RTX 5070 run is committed in
[`results/p2-t02-20270102.json`](results/p2-t02-20270102.json). See
[`RESULTS.md`](RESULTS.md) for the full `P2-T03` analysis, measurement
boundaries, observed trade-off, and follow-up tests.

## WSL2 mirrored-networking note

On this Legion WSL2 host the `127.0.0.1` loopback is not reachable (mirrored
networking): the server listens on `0.0.0.0` but `curl 127.0.0.1:8000` is
refused. Connect through the WSL Linux Tailscale interface (`tailscale ip -4`,
e.g. `100.112.18.72`) rather than `hostname -I | awk '{print $1}'`, because
`hostname -I` can list the Windows host's mirrored Tailscale address first
(which times out against Windows Firewall):

```bash
WSL_IP=$(tailscale ip -4 | head -n 1)
python3 client.py --base "http://${WSL_IP}:8000"
```

The readiness probe uses `/v1/models` (returns 200 once the engine is ready);
`/health` can lag briefly on first request after startup.

## Run record

- **Date:** 2026-12-28
- **Host:** `apailegion` (Legion WSL2, AMD64)
- **GPU:** RTX 5070 Laptop GPU, 8151 MiB, driver 617.71, CUDA 13.4 (sm_120)
- **Observed output (streaming):** 31 tokens, HTTP 200, ~1.04 s wall:
  > A GPU (Graphics Processing Unit) is a specialized computer processing unit
  > designed to handle complex mathematical and scientific computations,
  > rendering graphics, and other demanding tasks efficiently.
- **Peak VRAM while serving:** 6521 MiB used / 8151 MiB total (~1.4 GiB free)
- **First-run note:** engine init ~44 s (torch.compile ~16 s + CUDA graph
  capture), plus a one-time Triton driver.c build requiring `python3.12-dev`
  and `ninja-build`. Subsequent starts reuse the compile cache.
