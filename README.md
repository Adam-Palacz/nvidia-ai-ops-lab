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

The [roadmap](ROADMAP.md) tracks the work through P11. The next milestone
covers a baseline review, a single-GPU vLLM benchmark and failure diagnosis.
See the [validation plan](docs/validation-plan.md) for tasks and evidence.

For deeper work, use the [experiment backlog](docs/experiments.md) to pick
a controlled comparison and the [compute guide](docs/compute.md) to decide
whether local hardware, simulation or a physical cluster can answer it.

## Validated baseline

- ResNet18 TensorRT FP32/FP16 benchmarks on Jetson are complete and reproducible.
- The two-node, mixed-architecture K3s cluster is connected through Tailscale.
- Cross-node pod connectivity and bidirectional iperf3 traffic are validated.
- NVIDIA Container Runtime and Device Plugin expose one GPU on each node.
- CUDA workloads pass on Jetson Orin and RTX 5070; the PyTorch matrix
  multiplication test passes on the Legion worker.
- Cross-node PyTorch `all_reduce` passed on CPU tensors over Gloo/TCP.
  This test covers collective communication only. GPU DDP remains planned.
- NCCL is not supported on Jetson Orin. The tested NCCL 2.30 build fails during
  NVML P2P discovery, so mixed Jetson/RTX distributed workloads use Gloo.

Last validated on 2026-09-25. Live cluster access depends on the Jetson
control-plane and Tailscale being online.

## Repository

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
