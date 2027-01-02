# P2 vLLM Serving Benchmark Results (`P2-T02` / `P2-T03`)

Measured on **2027-01-02** on a standalone Legion WSL2 workstation (`apailegion`,
NVIDIA GeForce RTX 5070 Laptop GPU). These are local measurements from this
repository, not vendor specifications. Raw per-request and per-run data are
archived in [`results/p2-t02-20270102.json`](results/p2-t02-20270102.json).

## Test Setup & Pinned Versions

| Component | Observed / Pinned Value |
|---|---|
| Host | `apailegion` (Ubuntu 24.04 on WSL2, AMD64) |
| GPU | NVIDIA GeForce RTX 5070 Laptop GPU, 8151 MiB VRAM, 55 W power cap, Blackwell `sm_120` |
| Driver / CUDA | KMD `617.71` (`nvidia-smi 615.83`), CUDA UMD `13.4` |
| vLLM / PyTorch | `vLLM 0.36.0`, `torch 2.14.0+cu130` (FlashAttention 2 + FlashInfer + `torch.compile` + CUDA graphs) |
| Model & Tokenizer | `Qwen/Qwen2.5-0.5B-Instruct` @ `7ae557604adf67be50417f59c2c2f167def9a775` |
| Precision / Context | `bfloat16`, `--max-model-len 1024`, `--gpu-memory-utilization 0.9` |
| Cache Policy | `--no-enable-prefix-caching` (fixed OFF), `enable_chunked_prefill=True` |
| KV Cache Pool | 5,248 blocks (`3.84 GiB`, 335,872 tokens; 328× max concurrency at 1,024 tokens) |
| Sampling & Lengths | `temperature=0.0`, `max_tokens=64`, `ignore_eos=True`, `stream=True`, `include_usage=True` |
| Actual Token Lengths | **125** input tokens (min/mean/max: 125/125.0/125), **64** output tokens (min/mean/max: 64/64.0/64) |

## Exact Commands

Server (Terminal 1):

```bash
bash workloads/vllm/serve.sh --no-enable-prefix-caching --port 8002
```

Client (Terminal 2):

```bash
BASE="http://100.112.18.72:8002"
python3 workloads/vllm/benchmark.py \
  --base "$BASE" \
  --warmup 10 \
  --requests 100 \
  --concurrencies 1 4 \
  --repetitions 3 \
  --output workloads/vllm/results/p2-t02-20270102.json
```

Warmup: **10 / 10 succeeded** in `4.96 s` (`concurrency=1`), excluded from all
measured runs below.

## Per-Run Results

| Run | Concurrency | Successful / attempted | TTFT p50 / p95 (ms) | End-to-end p95 (ms) | Output tokens/s | Peak VRAM (MiB) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `c1-r1` | 1 | 100 / 100 | 46.26 / 77.03 | 598.63 | 132.76 | 6108 |
| `c1-r2` | 1 | 100 / 100 | 46.45 / 70.34 | 558.44 | 135.90 | 6108 |
| `c1-r3` | 1 | 100 / 100 | 44.88 / 73.55 | 581.44 | 134.47 | 6108 |
| `c4-r1` | 4 | 100 / 100 | 90.34 / 160.72 | 683.31 | 457.89 | 6092 |
| `c4-r2` | 4 | 100 / 100 | 93.26 / 144.46 | 623.42 | 471.40 | 6092 |
| `c4-r3` | 4 | 100 / 100 | 85.62 / 113.23 | 594.57 | 495.54 | 6092 |

**Failures:** `0 / 600` across all six measured runs (`0` HTTP errors, `0`
truncated streams).

### Aggregated Comparison (Mean Across 3 Repetitions)

| Metric | Concurrency 1 | Concurrency 4 | Delta (`c1 → c4`) |
|---|---:|---:|---:|
| Aggregate Output tokens/s | 134.38 | 474.94 | **3.53×** (88.4% scaling efficiency) |
| TTFT p50 (ms) | 45.86 | 89.74 | **+95.7%** (~1.96×) |
| TTFT p95 (ms) | 73.64 | 139.47 | **+89.4%** (~1.89×) |
| End-to-end p95 (ms) | 579.50 | 633.77 | **+9.4%** |
| Peak VRAM (MiB) | 6108 | 6092 | Flat (within 16 MiB desktop noise) |

## Observed Trade-Off Analysis

**Aggregate throughput vs. Time To First Token (TTFT):**
Increasing concurrency from `1` to `4` increased aggregate server throughput by
**3.53×** (`134.38 → 474.94 output tokens/s`, **88.4% parallel scaling
efficiency**) while increasing `End-to-end p95` by only **+9.4%**
(`579.50 → 633.77 ms`), at the cost of roughly **doubling TTFT** (`p50`:
`45.86 → 89.74 ms`, `p95`: `73.64 → 139.47 ms`).

**Why this happens:**
1. **Memory-bandwidth-bound decode amortization:** At `concurrency=1`, each
   autoregressive decode step reads the full `0.92 GiB` BF16 model weights from
   VRAM to produce a single token. Continuous batching at `concurrency=4`
   amortizes that weight read across up to 4 active sequences per step, so
   per-token decode speed barely degrades and `End-to-end p95` stays nearly
   flat.
2. **Prefill & scheduling contention drives TTFT:** With prefix caching
   disabled (`--no-enable-prefix-caching`), every request executes a full
   125-token prefill. Under `concurrency=4`, newly arriving requests queue
   briefly behind in-flight prefill/decode iterations, nearly doubling TTFT.
3. **Flat Peak VRAM (`6108` vs `6092 MiB`):** vLLM preallocates its
   PagedAttention KV cache pool (`5,248` blocks = `3.84 GiB` = `335,872`
   tokens) at engine startup. Four concurrent 189-token requests consume under
   0.3% of the preallocated pool; the 16 MiB difference reflects background
   Windows desktop GPU usage on the shared host.

## Measurement Boundaries & Limitations

- **Standalone single-host run:** Validates `apailegion` (RTX 5070 on WSL2)
  only; it does not validate Kubernetes/K3s scheduling or Jetson Orin edge
  execution.
- **Client-side timing boundary:** TTFT and end-to-end latency are measured at
  the Python streaming client over WSL2's `tailscale0` local interface
  (`100.112.18.72:8002`) and therefore include HTTP/SSE framing overhead.
- **Warmup asymmetry (`c4-r1 → c4-r3` trend):** The 10-request warmup ran at
  `concurrency=1`. As a result, `c4-r1` (`457.89 tok/s`, `TTFT p95 160.72 ms`)
  was slower than `c4-r3` (`495.54 tok/s`, `TTFT p95 113.23 ms`) as batch-4
  CUDA graph paths and laptop DVFS clocks settled.
- **Shared laptop GPU (55 W cap, WSL2):** `nvidia-smi` polls whole-GPU memory
  every 250 ms (baseline desktop usage ~339 MiB before vLLM startup), and
  thermal/power-cap DVFS introduces minor run-to-run variance.
- **Throughput type separation:** LLM `output tokens/s` (autoregressive decode
  across 64 steps with KV cache) must **not** be compared directly against
  ResNet18 TensorRT `QPS` (single fixed-cost vision forward pass in
  [`inference/resnet18/RESULTS.md`](../../inference/resnet18/RESULTS.md)).

## Follow-Up Tests

1. **Higher-concurrency knee (`P2-A`):** Sweep `concurrency = 1, 4, 8, 16, 32`
   with a dedicated per-level warmup (e.g., 10 requests at each concurrency) to
   locate the exact saturation point where `End-to-end p95` and `TTFT p95`
   inflect upward nonlinearly.
2. **Prefix caching impact (`P2-B`):** Re-run the identical 125-token prompt
   benchmark with `--enable-prefix-caching` ON versus OFF to quantify TTFT
   reduction on shared prefixes.
