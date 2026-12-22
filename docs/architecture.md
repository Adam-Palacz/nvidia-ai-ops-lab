# Architecture: Distributed AI Factory Lab

## Vision

**NVIDIA AI Ops Lab** started as a hands-on NVIDIA GPU and TensorRT lab on
Jetson and evolved into a **Distributed AI Factory Lab**: a heterogeneous AI
platform that spans edge, local workstation, and cloud compute across the full
AI lifecycle — from CUDA kernels and Kubernetes scheduling to model training,
high-throughput serving, autonomous agents, and AI Factory operations.

The long-term target concept is an **Adaptive AI Infrastructure Orchestrator**:
a platform that selects and provisions the right compute tier (local RTX,
Jetson edge, or cloud GPU/TPU) for a given workload, executes it, tears down
ephemeral resources, and uses historical telemetry and benchmark results to
improve future placement decisions.

> [!NOTE]
> This document explicitly separates the **Verified Current State** (hardware
> and components tested in this repository) from the **Target Architecture**
> (planned layers and ecosystem integrations).

## Seven-Layer Target Architecture

```mermaid
flowchart TB
    L7["07 · AI Agents & Applications<br/>NemoClaw · OpenShell · Nemotron · SpaceOps"]
    L6["06 · Model Serving & Inference<br/>vLLM · NIM · Triton · TensorRT / TensorRT Edge-LLM"]
    L5["05 · Model Development & Alignment<br/>NeMo · LoRA · SFT · DPO / GRPO · Cosmos"]
    L4["04 · Distributed Compute<br/>Ray (KubeRay) · PyTorch DDP · FSDP · Gloo / NCCL · Slurm"]
    L3["03 · Infrastructure Orchestration<br/>K3s · Kubernetes · Go Operators · Autoscaling"]
    L2["02 · AI Factory Management & Observability<br/>DSX · DSX Air · DSX Exchange · Prometheus · Grafana · DCGM"]
    L1["01 · Physical & Virtual Compute<br/>Jetson Orin Nano (ARM64) · Legion RTX 5070 (AMD64) · Cloud GPU"]

    L7 --> L6 --> L5 --> L4 --> L3 --> L2 --> L1
```

Cross-cutting concerns — **observability** (Prometheus, Grafana, DCGM, DSX
Exchange), **security/sandboxing** (Tailscale WireGuard mesh, OpenShell), and
**Spec Driven Development** (specs, ADRs, reproducible benchmarks) — span all
seven layers.

## Compute Tiers & Hardware Inventory

### Verified Hardware (Current Lab)

| Node | Role | CPU Arch | GPU | Memory | Runtime / Network |
|---|---|---|---|---|---|
| `adamp` | K3s control-plane, edge AI node | `arm64` | Jetson Orin Nano (Tegra) | 8 GB unified | Jetson Linux R39.2.1 (JetPack), driver 595.78 / CUDA 13.2, TensorRT 10.16.2, Tailscale `100.101.234.11` |
| `apailegion` | K3s GPU worker, Ray head + RTX worker | `amd64` | NVIDIA GeForce RTX 5070 Laptop GPU | 8151 MiB (~8 GB) VRAM | Ubuntu 24.04 on WSL2 (`/dev/dxg`), Tailscale `100.112.18.72` |

Cluster overlay: Flannel VXLAN over `tailscale0` (`10.42.0.0/16`). See
[docs/k3s-cluster.md](k3s-cluster.md) and
[ADR-0001](adr/0001-tailscale-vxlan-underlay.md).

### Planned Expansion (Cloud Burst & Edge)

| Tier | Target Hardware | Purpose |
|---|---|---|
| Cloud burst GPU | Ephemeral L40S / A100 / H100 (or TPU) | Workloads exceeding 8 GB VRAM: Cosmos world models, larger NIMs, multi-GPU NCCL/FSDP, NeMo RL/GRPO |
| Secondary workstation / homelab | Additional NVIDIA/AMD node (optional) | True multi-GPU NCCL training and GPU sharing (MPS / time-slicing) |
| External Edge / SpaceOps | Jetson Orin + ESP32 / sensors | Edge inference demonstrator, telemetry ingestion, onboard spacecraft/autonomy experiments |

## Hardware Feasibility Matrix

Because both current local nodes have **~8 GB GPU/unified memory**, workloads
are deliberately assigned to the tier where they run reliably:

| Technology / Workload | Target Tier | Status | Notes |
|---|---|---|---|
| CUDA C++, TensorRT FP32/FP16, Nsight Systems | Jetson / Legion | Verified | Separate TensorRT plans per GPU architecture ([ADR-0004](adr/0004-per-device-tensorrt-engines.md)) |
| FastAPI + Prometheus + Grafana + Triton | Jetson / Legion | Verified | ResNet18 baseline documented in `inference/resnet18/RESULTS.md` |
| K3s + Tailscale VXLAN + NVIDIA Device Plugin | Jetson + Legion | Verified | Requires `deviceIDStrategy: index` ([ADR-0002](adr/0002-nvidia-device-plugin-index-strategy.md)) |
| PyTorch Distributed (`all_reduce` / Gloo) | Jetson + Legion | Verified | NCCL unsupported on Jetson Orin ([ADR-0003](adr/0003-gloo-over-nccl-for-mixed-jetson-rtx.md)) |
| KubeRay heterogeneous scheduling (`JETSON` / `RTX`) | Jetson + Legion | Verified | `k8s/ray/hetero_probe.py` passed across ARM64 + AMD64 over ~324 ms WAN RTT ([EX-006](experiments/README.md#ex-006--heterogeneous-ray-task-scheduling-jetson--rtx)) |
| Small LLM from scratch (20–100M) & LoRA/SFT (1B–3B quantized) | Legion (8 GB VRAM) | Planned | Fits locally with QLoRA / gradient checkpointing |
| vLLM serving (small/quantized models) | Legion (8 GB VRAM) | Planned | Constrained by 8 GB VRAM; suited for 1B–3B (FP16) or 4-bit 7B–8B models |
| TensorRT Edge-LLM | Jetson Orin | Planned | Verify exact JetPack compatibility before implementation |
| NemoClaw + OpenShell + MCP ops agent | Legion or Jetson | Planned | Backed by local vLLM or remote endpoint |
| DSX Air / DSX Exchange (MQTT event bus + telemetry) | Virtual + Local K3s | Planned | Bridge cluster metrics/events into DSX Exchange |
| Go Kubernetes Operator & custom scheduling | Local K3s | Planned | Foundation for Adaptive AI Infrastructure Orchestrator |
| Multi-GPU NCCL, FSDP/ZeRO, larger NIM, NeMo RL/GRPO | Cloud GPU | Planned | Ephemeral provisioning + teardown |
| Cosmos world models & synthetic data | Cloud GPU → Jetson | Planned | Weights (e.g., ~32 GB for Nano class) require cloud GPU; distilled/edge models deploy to Jetson |

## Adaptive AI Infrastructure Orchestrator (Target Flow)

```mermaid
flowchart LR
    Req["Workload Spec<br/>(model, VRAM, SLA, budget)"] --> Router["Policy & Cost Router<br/>(Go Operator + Metrics DB)"]
    Router -->|Edge / Low-power| Jetson["Jetson Orin Nano"]
    Router -->|Local / <=8 GB VRAM| Legion["Legion RTX 5070"]
    Router -->|Heavy / >8 GB or Multi-GPU| Cloud["Ephemeral Cloud GPU"]
    Jetson --> Telemetry["Telemetry & Benchmark Store<br/>(Prometheus / DSX Exchange)"]
    Legion --> Telemetry
    Cloud --> Telemetry
    Telemetry -->|Feedback loop| Router
```

Every completed phase adds either a concrete execution backend, a benchmarked
workload, or a telemetry/control-plane primitive required by this loop.
