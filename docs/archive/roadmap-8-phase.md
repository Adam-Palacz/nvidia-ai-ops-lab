# Roadmap: Distributed AI Factory Lab

> [!NOTE]
> **Archived.** This 8-phase roadmap is superseded by the current
> [P0–P11 roadmap](../../ROADMAP.md). Kept for historical reference.

This roadmap defines the eight phases of **NVIDIA AI Ops Lab** from verified
local foundations to an adaptive, multi-tier AI Factory platform.

Each phase is executed in **vertical slices** following
[Spec Driven Development](../sdd/methodology.md): write a concise spec, record
architectural decisions in `docs/adr/`, implement, validate with reproducible
checks, and log measured outcomes in `docs/experiments/`.

## Phase Overview

| Phase | Domain | Key Technologies | Status |
|---|---|---|---|
| **01** | Infrastructure foundation | CUDA, TensorRT, Triton, FastAPI, Prometheus/Grafana, K3s, Tailscale VXLAN, NVIDIA Device Plugin | **Completed** (minor follow-ups open) |
| **02** | Distributed computing | PyTorch Gloo DDP, KubeRay heterogeneous scheduling, NCCL / FSDP / Slurm (cloud) | **In Progress** |
| **03** | Model engineering | NeMo AutoModel, small LLM pretraining (20–100M), LoRA/SFT, DPO/GRPO, evaluation | **Planned** |
| **04** | Inference engineering | vLLM, TensorRT Edge-LLM, TensorRT-LLM, NIM, Model Optimizer (quantization) | **Planned** |
| **05** | Agentic AI | NemoClaw, OpenShell sandbox, MCP infrastructure tools, custom ops model | **Planned** |
| **06** | AI Factory integration | NVIDIA DSX Air, DSX Exchange (MQTT), DCGM telemetry, energy/cost awareness | **Planned** |
| **07** | Adaptive compute platform | Go Kubernetes Operator, CRDs, elastic cloud GPU provisioning & teardown | **Planned** |
| **08** | Physical & Space AI | NVIDIA Cosmos, synthetic mission data, edge deployment for SpaceOps | **Planned** |

---

## Detailed Phase Breakdown

### Phase 01 — Infrastructure Foundation (`Completed`)
**Delivered:**
- CUDA C++ vector addition and CPU vs. GPU benchmark (`cuda/vector-add/`).
- ResNet18 ONNX → strict FP32 & FP16 TensorRT pipeline on Jetson Orin Nano:
  - 3.8× FP16 throughput speedup over FP32 at 1 stream (1106.7 vs 291.5 QPS).
  - 1402.4 QPS peak at 4 FP16 streams; CUDA Graph reduces enqueue overhead by 97.9% (+12.9% 1-stream throughput).
- Observable FastAPI inference service + Prometheus/Grafana dashboards + Triton model config (`inference/resnet18/`).
- Two-node mixed-architecture K3s cluster (`adamp` ARM64 + `apailegion` AMD64) connected via Flannel VXLAN over Tailscale, with NVIDIA Container Toolkit and Device Plugin exposing 1 GPU per node (`scripts/`, `k8s/`, `docs/k3s-cluster.md`).

**Known follow-ups (non-blocking):**
- Persistent CUDA device buffers and optional CUDA Graph path in `inference/resnet18/app/infer.py`.
- Investigate Tailscale `CONNMARK --nfmask` warning on Jetson.

---

### Phase 02 — Distributed Computing (`In Progress`)
**Delivered:**
- Cross-node PyTorch `all_reduce` over Gloo/TCP (`k8s/distributed/gloo-cross-node-test.yaml`).
- Root-cause characterization of NCCL unavailability on Jetson Orin ([ADR-0003](../adr/0003-gloo-over-nccl-for-mixed-jetson-rtx.md)).
- Initial `RayCluster` manifest and heterogeneous task placement probe (`k8s/ray/`).

**Exit criteria for local milestone:**
- [x] Verify KubeRay operator + `nvidia-lab-ray` cluster health across `apailegion` and `adamp` (verified over ~324 ms WAN Tailscale link — [EX-005](../experiments/README.md#ex-005--wan-live-health-check--kuberay-cluster-verification)).
- [x] Pass `k8s/ray/hetero_probe.py` showing distinct `JETSON` and `RTX` placement with GPU visibility ([EX-006](../experiments/README.md#ex-006--heterogeneous-ray-task-scheduling-jetson--rtx)).
- [ ] Run one real multi-stage Ray workload (e.g., preprocessing/scoring split or fine-tuning job) instead of synthetic pings only.
- [x] Document and commit `k8s/ray/` + experiment log entry.

**Cloud-tier extension (later):**
- Multi-GPU NCCL + PyTorch FSDP/ZeRO validation on cloud GPUs.
- GPU sharing experiments (MPS, Kubernetes time-slicing, contention measurement).
- Slurm / MPI / RDMA (RoCE/InfiniBand) exploration in lab or simulated environment.

---

### Phase 03 — Model Engineering (`Planned`)
**Goal:** Master the full LLM lifecycle through two concrete tracks:
1. **Small model from scratch (Legion 8 GB VRAM):** custom tokenizer → 20–100M parameter Transformer → NeMo pretraining → SFT → evaluation.
2. **Practical domain fine-tuning (Legion / Cloud burst):** Nemotron or Qwen base model → custom AI-Ops / CUDA / Kubernetes dataset → NeMo + LoRA/SFT → alignment (DPO/GRPO) → repeatable eval benchmark.

**Exit criteria:**
- [ ] Reproducible training spec, dataset manifest, and eval harness.
- [ ] Measurable benchmark improvement over base model on infrastructure/CUDA diagnostics tasks.
- [ ] Automated checkpoint promotion criteria documented.

---

### Phase 04 — Inference Engineering (`Planned`)
**Goal:** Production-grade LLM & edge serving with quantified latency/throughput trade-offs.
- Serve fine-tuned model via **vLLM** on Legion RTX 5070 (measure TTFT, ITL, KV-cache utilization, continuous batching).
- Quantize and optimize models with **NVIDIA Model Optimizer** (FP8/INT4/AWQ where supported).
- Deploy an edge LLM on Jetson Orin using **TensorRT Edge-LLM** (after verifying JetPack/TensorRT compatibility).
- Benchmark **NVIDIA NIM** / **TensorRT-LLM** (cloud burst for larger models) against vLLM.

---

### Phase 05 — Agentic AI (`Planned`)
**Goal:** Connect our own served model to safe infrastructure automation.
- Deploy **NemoClaw** inside **OpenShell** sandbox backed by local vLLM (or remote endpoint).
- Expose read-only cluster telemetry and gated operational tools via **MCP** (Prometheus queries, `kubectl` diagnostics, compute recommendations).
- Require explicit approval gates before mutating actions; evaluate agent accuracy on fault-injection scenarios.

---

### Phase 06 — AI Factory Integration (`Planned`)
**Goal:** Bridge the physical lab with NVIDIA AI Factory tooling.
- Model AI Factory fabric topologies in **NVIDIA Air / DSX Air** (BGP, EVPN, VXLAN, MLAG).
- Deploy **DSX Exchange** (MQTT event bus + schemas) and publish physical cluster telemetry (DCGM / `tegrastats` / Prometheus).
- Experiment with power/energy-aware scheduling concepts (DSX Flex / Jetson power modes).

---

### Phase 07 — Adaptive Compute Platform (`Planned`)
**Goal:** Build the **Adaptive AI Infrastructure Orchestrator** core.
- Write a **Go Kubernetes Operator** with custom CRDs (e.g., `ComputeJob` / `WorkloadProfile`).
- Route jobs automatically between `JETSON`, `RTX`, and ephemeral cloud GPU instances based on VRAM, latency SLA, and historical benchmark telemetry.
- Automate cloud resource provisioning and guaranteed teardown after job completion.

---

### Phase 08 — Physical & Space AI (`Planned`)
**Goal:** Extend the platform toward Physical AI and SpaceOps.
- Generate synthetic visual/mission datasets using **NVIDIA Cosmos** (cloud GPU).
- Fine-tune and quantize compact vision/autonomy models.
- Deploy and benchmark on Jetson Orin as an onboard spacecraft computer demonstrator, optionally integrating external edge sensors (ESP32).
