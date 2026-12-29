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

## Client unit test (CPU-only)

Validates SSE parsing, request payload fields, and empty-stream error handling
against a local mock HTTP server (no GPU or vLLM process required):

```bash
python3 -m unittest discover -s workloads/vllm -v
```

## WSL2 mirrored-networking note

On this Legion WSL2 host the `127.0.0.1` loopback is not reachable (mirrored
networking): the server listens on `0.0.0.0` but `curl 127.0.0.1:8000` is
refused. Connect through the WSL IP instead:

```bash
WSL_IP=$(hostname -I | awk '{print $1}')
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
