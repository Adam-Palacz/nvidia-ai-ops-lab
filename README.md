# NVIDIA AI Ops Lab

A hands-on **Distributed AI Factory Lab** spanning heterogeneous NVIDIA
hardware, Kubernetes orchestration, inference optimization, distributed
compute, and full-lifecycle AI engineering:

```text
Jetson Orin Nano (ARM64, 8 GB unified, K3s control-plane)
                    │
             Tailscale underlay (WireGuard + Flannel VXLAN)
                    │
Legion WSL2 (AMD64, RTX 5070 8 GB VRAM, K3s agent)
                    │
                   K3s + NVIDIA Device Plugin
                    │
         KubeRay · PyTorch · TensorRT · Triton
                    │
        Planned: NeMo · vLLM · NemoClaw · DSX · Go Operator
```

The Tailscale link is the underlay for Flannel VXLAN ([ADR-0001](docs/adr/0001-tailscale-vxlan-underlay.md)).
It replaces direct VXLAN over WSL mirrored networking, which did not deliver
inbound UDP 8472 traffic from the LAN to WSL, and also enables cross-continent
cluster operation.

## Project Documentation (Spec Driven Development)

- [Architecture](docs/architecture.md) — 7-layer Distributed AI Factory Lab
  vision, verified vs. planned compute tiers, and hardware feasibility matrix
- [Roadmap](docs/roadmap.md) — 8-phase roadmap from infrastructure foundation
  to adaptive compute orchestration and Physical/Space AI
- [SDD Methodology & Templates](docs/sdd/methodology.md) — spec, ADR, and
  experiment workflow
- [Architecture Decision Records](docs/adr/README.md) — recorded platform and
  architecture trade-offs
- [Experiment Journal](docs/experiments/README.md) — measured benchmarks and
  live validation logs
- [K3s Cluster Runbook](docs/k3s-cluster.md) — setup, validation, and
  troubleshooting

## Roadmap

The [roadmap](ROADMAP.md) tracks the work through P7. The next milestone
covers a baseline review, a single-GPU vLLM benchmark and failure diagnosis.
See the [validation plan](docs/validation-plan.md) for tasks and evidence.

## Current Verified Status

- **Phase 01 (Infrastructure foundation) — Completed:**
  - ResNet18 TensorRT FP32/FP16 & CUDA Graph benchmarks on Jetson (3.8× FP16
    speedup at 1 stream, 1402.4 QPS peak at 4 streams).
  - Observable FastAPI + Prometheus/Grafana serving stack and Triton model
    config.
  - Two-node mixed-architecture K3s cluster (`adamp` ARM64 + `apailegion`
    AMD64) connected via Tailscale with NVIDIA Device Plugin exposing 1 GPU per
    node ([ADR-0002](docs/adr/0002-nvidia-device-plugin-index-strategy.md)).
  - CUDA workloads pass on both nodes; PyTorch GPU matmul passes on Legion.
- **Phase 02 (Distributed computing) — In Progress:**
  - Cross-node PyTorch `all_reduce` passes over Gloo/TCP
    ([ADR-0003](docs/adr/0003-gloo-over-nccl-for-mixed-jetson-rtx.md)).
  - KubeRay operator and `nvidia-lab-ray` `RayCluster` (`2/2` workers, `2`
    GPUs) are `ready` across both nodes; heterogeneous task scheduling passes
    via `k8s/ray/hetero_probe.py` (`Orin (nvgpu)` + `RTX 5070 Laptop GPU`, see
    [EX-006](docs/experiments/README.md#ex-006--heterogeneous-ray-task-scheduling-jetson--rtx)).
    Next: real multi-stage Ray workload.

Last live cluster check: **2026-11-26** (direct Tailscale link at ~324 ms WAN
RTT; see [EX-005](docs/experiments/README.md#ex-005--wan-live-health-check--kuberay-cluster-verification)).

## Repository Layout

```text
cuda/vector-add/              CUDA kernel and CPU/GPU benchmark
docs/
  architecture.md             7-layer target architecture & hardware matrix
  roadmap.md                  8-phase roadmap & exit criteria
  k3s-cluster.md              Cluster runbook & troubleshooting
  adr/                        Architecture Decision Records (ADR-0001+)
  experiments/                Chronological experiment journal (EX-001+)
  sdd/                        Spec Driven Development methodology & templates
  specs/                      Feature & experiment specifications
k8s/                          GPU, networking, distributed PyTorch, and Ray manifests
scripts/                      K3s, Tailscale, and NVIDIA runtime bootstrap
inference/resnet18/           Phase 01 TensorRT, FastAPI, Triton & telemetry pipeline
```

Generated models, TensorRT engines, kubeconfigs, credentials, virtual
environments, and profiler reports are intentionally excluded from Git
([ADR-0004](docs/adr/0004-per-device-tensorrt-engines.md)).

## Cluster Quick Start

The scripts discover the local Tailscale IPv4 address. The agent token is passed
only through the environment and must not be committed.

```bash
# Jetson control-plane
sudo ./scripts/setup-tailscale.sh
sudo ./scripts/bootstrap-k3s-server.sh

# Legion WSL agent
sudo ./scripts/setup-tailscale.sh
sudo env \
  K3S_URL=https://100.101.234.11:6443 \
  K3S_TOKEN='<read from the server at runtime>' \
  ./scripts/join-k3s-agent.sh
sudo ./scripts/setup-nvidia-runtime.sh
```

Install the device plugin and run the GPU checks by following
[`k8s/nvidia-device-plugin/README.md`](k8s/nvidia-device-plugin/README.md).
Operational details and troubleshooting are in
[`docs/k3s-cluster.md`](docs/k3s-cluster.md).

## Phase 01: TensorRT Inference

Exports ResNet18 to ONNX, builds strict FP32 and FP16 TensorRT engines,
serves inference through FastAPI, and exposes Prometheus/Grafana telemetry:

```bash
cd inference/resnet18
python3 export.py
./scripts/build_engines.sh
sudo docker compose up --build -d
```

See the [ResNet18 guide](inference/resnet18/README.md) and
[measured results](inference/resnet18/RESULTS.md).
