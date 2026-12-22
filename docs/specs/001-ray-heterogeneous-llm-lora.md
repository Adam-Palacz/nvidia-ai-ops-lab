# SPEC-001: Heterogeneous Ray Pipeline — AI-Ops Mini-LLM LoRA Fine-Tuning & Cross-Node Evaluation

- **Phase:** 02 (Distributed Computing) → 03 (Model Engineering)
- **Status:** Draft
- **Owner:** Adam Palacz
- **Date:** 2026-12-01
- **Target Hardware:** Legion RTX 5070 Laptop GPU (`apailegion`, AMD64, 8 GB VRAM, 31 GiB RAM) + Jetson Orin Nano (`adamp`, ARM64, 7.3 GiB unified RAM)

## 1. Objective

Complete the local milestone of **Phase 02** and establish the first end-to-end
vertical slice of **Phase 03** by replacing synthetic Ray probes with a real,
reproducible multi-stage ML pipeline executed on `default/nvidia-lab-ray`:

1. Curate and validate a compact **AI-Ops / CUDA / Kubernetes / TensorRT**
   instruction dataset grounded in real lab diagnostics.
2. Fine-tune a small open-weights LLM with **LoRA (BF16)** on the `RTX` Ray
   worker (`apailegion`), measuring loss reduction, throughput, and peak VRAM.
3. Run before-vs-after evaluation and dispatch lightweight result verification
   and telemetry aggregation to the `JETSON` Ray worker (`adamp`) across the
   Tailscale WAN link without transferring multi-GB weights over WAN.

## 2. Scope & Non-Goals

**In scope:**
- Right-sizing `k8s/ray/raycluster.yaml` memory/CPU limits on `apailegion` so
  PyTorch + Hugging Face training does not OOM-kill the `rtx` worker pod.
- Providing a reproducible Python/CUDA 12.8 (`sm_120` Blackwell-compatible)
  runtime for the `rtx` worker (`torch` cu128, `transformers`, `peft`,
  `datasets`, `accelerate`).
- A versioned, deterministic JSONL AI-Ops diagnostic dataset (train + held-out
  eval split) stored in Git.
- A Ray driver script (and optional `RayJob` manifest) orchestrating:
  - Stage 1 (`JETSON`): dataset schema validation, split checks, and edge node
    metadata capture.
  - Stage 2 (`RTX`, `num_gpus=1`): baseline held-out eval loss & sample outputs.
  - Stage 3 (`RTX`, `num_gpus=1`): LoRA SFT fine-tuning + adapter export.
  - Stage 4 (`RTX` → `JETSON`): post-training held-out eval + compact JSON
    report comparison & pass/fail assertion on `JETSON`.
- Logging measured results in `docs/experiments/README.md` (`EX-007`).

**Out of scope (Non-goals):**
- Multi-GPU DDP/FSDP across Jetson and RTX (blocked by NCCL/Tegra — see
  [ADR-0003](../adr/0003-gloo-over-nccl-for-mixed-jetson-rtx.md)).
- Deploying the fine-tuned model to vLLM or TensorRT Edge-LLM (covered in
  Phase 04 / `SPEC-002`).
- Training models larger than 3B parameters locally or transferring full base
  model checkpoints over the ~324 ms Tailscale WAN link.

## 3. Constraints & Assumptions

Verified live on `2026-12-01` via `k3s kubectl`:

- **Node capacity:**
  - `apailegion` (`amd64`): 16 CPU allocatable, ~31 GiB RAM, 922 GB `/tmp`
    free, **RTX 5070 Laptop GPU (8151 MiB VRAM, Blackwell `sm_120`, driver
    `617.71`)**.
  - `adamp` (`arm64`): 6 CPU allocatable, ~7.3 GiB unified RAM (shared with K3s
    control-plane + `kuberay-operator`), 811 GB `/tmp` free, **Orin (`nvgpu`)**.
- **Current Ray worker gap:**
  - Both `rayproject/ray:2.52.0-gpu` and `rayproject/ray:2.52.0` ship Python
    `3.10.19` with **no `torch`, `transformers`, `peft`, or `datasets`**.
  - Current `k8s/ray/raycluster.yaml` limits the `rtx` worker to `memory: 2Gi`
    and `cpu: 2`, which will OOM during model loading and LoRA optimization.
- **Blackwell (`sm_120`) requirement:**
  - PyTorch on `apailegion` **must** use CUDA 12.8+ wheels (`cu128`, PyTorch
    ≥ 2.7) so `sm_120` kernels execute natively.
  - Use native **BF16 LoRA** (`peft` + gradient checkpointing) instead of
    `bitsandbytes` 4-bit to avoid fragile `sm_120` native extension builds.
- **VRAM budget (≤ 8151 MiB on RTX 5070):**
  - Default base model: **`Qwen/Qwen2.5-0.5B-Instruct`** (BF16 weights ~1.0 GB;
    peak LoRA training VRAM ~2.5–3.5 GB — fast, reliable, leaves wide headroom).
  - Configurable via `--model` (e.g., `Qwen/Qwen2.5-1.5B-Instruct`, ~5–6.5 GB
    peak VRAM with gradient checkpointing and `max_seq_len=512`).
- **WAN latency (~324 ms RTT Poland ↔ Asia):**
  - Keep cross-node Ray object payloads tiny (< 1 MB: JSONL dataset, metrics,
    and evaluation summaries). Model weights and Hugging Face cache stay
    strictly local to `apailegion`.

## 4. Design

### 4.1 Cluster Resource Update (`k8s/ray/raycluster.yaml`)

- **`rtx` worker group (`apailegion`):**
  - Increase `requests` / `limits` to `cpu: 2 / 4`, `memory: 4Gi / 12Gi`,
    `nvidia.com/gpu: 1`.
  - Mount a host/local cache volume (or `emptyDir`) at `/tmp/hf-cache` and set
    `HF_HOME=/tmp/hf-cache` so repeated runs do not re-download weights.
  - Set `RAY_ACCEL_ENV_VAR_OVERRIDE_ON_ZERO=0` to silence Ray's deprecation
    warning on CPU-only tasks.
- **`jetson` worker group (`adamp`):**
  - Keep conservative limits (`cpu: 1 / 2`, `memory: 1Gi / 2Gi`) to protect the
    K3s control-plane on 7.3 GiB unified memory.
- **PyTorch / HF Dependencies on `rtx`:**
  - **Option A (Recommended):** Build a small local image `ray-rtx-ml:2.52.0`
    (`FROM rayproject/ray:2.52.0-gpu` + `pip install torch --index-url https://download.pytorch.org/whl/cu128` + `transformers peft datasets accelerate`), imported into K3s `containerd` on `apailegion`. Instant pod startup, deterministic versions, zero runtime pip latency.
  - **Option B:** Ray `runtime_env={"pip": [...]}` at job submission time
    (slower first run, installs PyTorch into worker venv dynamically).

### 4.2 Pipeline Layout (`workloads/ray-lora/`)

```text
workloads/ray-lora/
  README.md                 Run instructions and expected outputs
  data/
    aiops_train.jsonl       Curated NVIDIA AI-Ops / CUDA / K8s Q&A (~40–60 examples)
    aiops_eval.jsonl        Held-out evaluation set (~10–15 examples with rubric keywords)
  pipeline.py               Ray driver orchestrating Stages 1–4 across JETSON & RTX
  rayjob.yaml               Optional KubeRay RayJob manifest (submit mode)
```

### 4.3 Execution Flow

```mermaid
flowchart LR
    D["Ray Driver (head)"] --> S1["Stage 1 · JETSON<br/>Validate dataset & capture edge env"]
    S1 --> S2["Stage 2 · RTX GPU<br/>Baseline eval (loss + rubric)"]
    S2 --> S3["Stage 3 · RTX GPU<br/>LoRA SFT (BF16) + save adapter"]
    S3 --> S4["Stage 4 · RTX GPU<br/>Post-SFT eval (loss + rubric)"]
    S4 --> S5["Stage 5 · JETSON<br/>Aggregate diff, verify pass criteria,<br/>emit JSON report"]
```

## 5. Acceptance Criteria & Verification

- [ ] **AC-1 (Cluster healthy after resize):** Both `jetson` and `rtx` workers
  report `Ready` in `k3s kubectl get pods -l ray.io/cluster=nvidia-lab-ray` and
  `ray status` shows `1.0 JETSON`, `1.0 RTX`, `2.0 GPU`.
- [ ] **AC-2 (Blackwell CUDA verified):** On the `rtx` worker,
  `torch.cuda.is_available() == True` and a small BF16 matmul executes cleanly
  on `NVIDIA GeForce RTX 5070 Laptop GPU` (`sm_120`).
- [ ] **AC-3 (Heterogeneous placement):** Pipeline logs prove Stages 1 & 5
  executed on `adamp` (`10.42.0.x`) and Stages 2–4 executed on `apailegion`
  (`10.42.2.x`, GPU).
- [ ] **AC-4 (Measurable training improvement):** Held-out `eval_loss` strictly
  decreases after LoRA fine-tuning (`post_eval_loss < base_eval_loss`), and
  peak VRAM stays safely below `7500 MiB`.
- [ ] **AC-5 (Reproducibility & Logging):** Machine-readable JSON summary saved
  and documented as `EX-007` in `docs/experiments/README.md`.

## 6. Related ADRs & Experiments

- ADRs: [ADR-0001](../adr/0001-tailscale-vxlan-underlay.md),
  [ADR-0002](../adr/0002-nvidia-device-plugin-index-strategy.md),
  [ADR-0003](../adr/0003-gloo-over-nccl-for-mixed-jetson-rtx.md)
- Experiments:
  [EX-005](../experiments/README.md#ex-005--wan-live-health-check--kuberay-cluster-verification),
  [EX-006](../experiments/README.md#ex-006--heterogeneous-ray-task-scheduling-jetson--rtx)
