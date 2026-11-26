# Experiment Journal

Chronological record of verified experiments, benchmarks, and operational
checks across **NVIDIA AI Ops Lab**. Use
[docs/sdd/templates/experiment-template.md](../sdd/templates/experiment-template.md)
for new entries.

## Summary Index

| ID | Date | Phase | Experiment | Status |
|---|---|---|---|---|
| [EX-001](#ex-001--resnet18-tensorrt-fp32-vs-fp16--cuda-graphs-on-jetson) | 2026-09-23 | 01 | ResNet18 TensorRT FP32 vs. FP16 & CUDA Graphs on Jetson | PASS |
| [EX-002](#ex-002--cross-node-k3s-flannel-vxlan-over-tailscale) | 2026-09-25 | 01 | Cross-node K3s Flannel VXLAN over Tailscale | PASS |
| [EX-003](#ex-003--gpu-scheduling-on-mixed-arm64-tegra--amd64-wsl2-cluster) | 2026-09-25 | 01 | GPU scheduling on mixed ARM64 Tegra + AMD64 WSL2 cluster | PASS |
| [EX-004](#ex-004--cross-node-pytorch-all_reduce-gloo-vs-nccl) | 2026-09-25 | 02 | Cross-node PyTorch `all_reduce` (Gloo vs. NCCL) | PASS (Gloo) / BLOCKED (NCCL) |
| [EX-005](#ex-005--wan-live-health-check--kuberay-cluster-verification) | 2026-11-26 | 02 | Cross-continent WAN health check & KubeRay cluster status | PASS |
| [EX-006](#ex-006--heterogeneous-ray-task-scheduling-jetson--rtx) | 2026-11-26 | 02 | Heterogeneous Ray task scheduling (`JETSON` + `RTX`) over WAN | PASS |

---

## EX-001 — ResNet18 TensorRT FP32 vs. FP16 & CUDA Graphs on Jetson

- **Date:** 2026-09-23
- **Phase / Spec:** Phase 01
- **Status:** PASS
- **Environment:**
  - Node: `adamp` (Jetson Orin Nano Super Developer Kit, 25 W mode, DVFS)
  - Stack: Jetson Linux R39.2.1, TensorRT 10.16.2, Nsight Systems 2025.6.3
- **Artifacts:** [inference/resnet18/RESULTS.md](../../inference/resnet18/RESULTS.md),
  [phase1.json](../../inference/resnet18/benchmarks/results/phase1.json)

### Measured Results

| Mode | Throughput (QPS) | Mean Latency (ms) | Mean Enqueue (ms) | Mean GPU Util. |
|---|---:|---:|---:|---:|
| FP32, 1 stream | 291.5 | 3.468 | — | 95.6% |
| FP16, 1 stream | 1106.7 | 0.943 | 0.293 | 95.7% |
| FP16, 1 stream + CUDA Graph | 1249.8 | 0.839 | 0.006 | — |
| FP16, 2 streams (recommended) | 1356.9 | 1.527 | — | 96.5% |
| FP16, 4 streams (peak) | **1402.4** | 2.908 | — | 96.5% |
| FP16, 8 streams (oversubscribed) | 1317.9 | 6.120 | — | 96.8% |

### Key Takeaways

- FP16 delivers **3.8×** throughput over strict FP32 at 1 stream and halves serialized engine size (~44 MiB → ~22 MiB).
- CUDA Graph cuts enqueue time by **97.9%** (+12.9% throughput at 1 stream).
- Under FastAPI load testing (concurrency 4, 46.49 ms total), host-side overhead (`other/queue` 35.59 ms + preprocessing 9.53 ms) dominates sub-millisecond GPU compute (0.94 ms).

---

## EX-002 — Cross-Node K3s Flannel VXLAN Over Tailscale

- **Date:** 2026-09-25
- **Phase / Spec:** Phase 01 / [ADR-0001](../adr/0001-tailscale-vxlan-underlay.md)
- **Status:** PASS
- **Environment:** `adamp` (ARM64 control-plane) ↔ `apailegion` (AMD64 WSL2 agent), LAN over `tailscale0`
- **Artifacts:** [k8s/networking/cross-node-test.yaml](../../k8s/networking/cross-node-test.yaml), [docs/k3s-cluster.md](../k3s-cluster.md)

### Measured Results

| Metric | Value | Notes |
|---|---:|---|
| Pod-to-pod ping (LAN) | ~9 ms | Jetson ↔ WSL pod CIDR (`10.42.0.0/24` ↔ `10.42.2.0/24`) |
| `iperf3` forward (20s) | ~164 Mbit/s | Wi-Fi variability |
| `iperf3` reverse (20s) | ~132 Mbit/s | Wi-Fi variability |

---

## EX-003 — GPU Scheduling on Mixed ARM64 Tegra + AMD64 WSL2 Cluster

- **Date:** 2026-09-25
- **Phase / Spec:** Phase 01 / [ADR-0002](../adr/0002-nvidia-device-plugin-index-strategy.md)
- **Status:** PASS
- **Artifacts:** [k8s/gpu-test.yaml](../../k8s/gpu-test.yaml),
  [k8s/jetson-gpu-test.yaml](../../k8s/jetson-gpu-test.yaml),
  [k8s/pytorch-gpu.yaml](../../k8s/pytorch-gpu.yaml)

### Key Takeaways

- Both nodes expose `nvidia.com/gpu: 1` once `deviceIDStrategy: index` is configured.
- CUDA vector-add passes on Jetson; CUDA device check and 4096×4096 PyTorch FP32 matmul pass on Legion RTX 5070.

---

## EX-004 — Cross-Node PyTorch `all_reduce` (Gloo vs. NCCL)

- **Date:** 2026-09-25
- **Phase / Spec:** Phase 02 / [ADR-0003](../adr/0003-gloo-over-nccl-for-mixed-jetson-rtx.md)
- **Status:** PASS (Gloo) / BLOCKED (NCCL on Jetson)
- **Artifacts:** [k8s/distributed/gloo-cross-node-test.yaml](../../k8s/distributed/gloo-cross-node-test.yaml)

### Key Takeaways

- Gloo/TCP 2-rank `all_reduce` succeeded (`1.0 + 2.0 = 3.0`, `DISTRIBUTED TEST: PASSED`).
- NCCL 2.30.7 failed on Jetson during NVML P2P discovery (`nvmlDeviceGetP2PStatus ... Not Supported`); `NCCL_P2P_DISABLE=1` does not bypass this.

---

## EX-005 — WAN Live Health Check & KubeRay Cluster Verification

- **Date:** 2026-11-26
- **Phase / Spec:** Phase 02
- **Status:** PASS
- **Environment:**
  - `apailegion` (Asia, WSL2, RTX 5070 Laptop GPU 8151 MiB, driver `617.71`, K3s `v1.37.2+k3s1`)
  - `adamp` (Poland, Jetson Orin Nano, K3s `v1.36.4+k3s1`)
  - Network: Direct Tailscale WireGuard tunnel (`100.112.18.72` ↔ `100.101.234.11`), **324 ms RTT**

### Observed State

| Check | Result |
|---|---|
| `nvidia-smi` on `apailegion` | RTX 5070 Laptop GPU, 8151 MiB, driver `617.71` |
| `tailscale ping 100.101.234.11` | Direct peer-to-peer pong in **324 ms** |
| `k3s kubectl get nodes` (via Tailscale IP) | Both `adamp` and `apailegion` `Ready` |
| NVIDIA Device Plugin (`kube-system`) | `1/1 Running` on both nodes |
| `ray-system/kuberay-operator` | `1/1 Running` on `adamp` |
| `default/nvidia-lab-ray` (`RayCluster`) | `STATUS: ready`, `2/2` available workers, `2` GPUs allocated (`head` + `rtx-worker` on `apailegion`, `jetson-worker` on `adamp`) |

### Findings & Follow-ups

- Local `~/.kube/config` on `apailegion` still referenced the old LAN IP (`https://192.168.0.57:6443`) instead of Tailscale (`https://100.101.234.11:6443`).
- Minor K3s version skew detected: `v1.36.4+k3s1` on control-plane (`adamp`) vs. `v1.37.2+k3s1` on worker (`apailegion`).
- Next experiment (`EX-006`): run `k8s/ray/hetero_probe.py` against the live `nvidia-lab-ray` cluster over the 324 ms WAN link and verify heterogeneous `JETSON` / `RTX` task execution.

---

## EX-006 — Heterogeneous Ray Task Scheduling (`JETSON` + `RTX`)

- **Date:** 2026-11-26
- **Phase / Spec:** Phase 02
- **Status:** PASS
- **Environment:**
  - RayCluster: `default/nvidia-lab-ray` (Ray `2.52.0`)
  - Head: `nvidia-lab-ray-head-wrccp` (`apailegion`, `10.42.2.156`, `num-cpus: 0`)
  - Workers: `nvidia-lab-ray-jetson-worker-fjnwb` (`adamp`, `10.42.0.75`) and `nvidia-lab-ray-rtx-worker-9dlzf` (`apailegion`, `10.42.2.157`)
  - Network: Direct Tailscale WireGuard tunnel across continents (~324 ms RTT)
- **Artifacts:** [k8s/ray/raycluster.yaml](../../k8s/ray/raycluster.yaml),
  [k8s/ray/hetero_probe.py](../../k8s/ray/hetero_probe.py)

### Setup & Command

```bash
HEAD=$(kubectl get pod -l ray.io/node-type=head -o jsonpath='{.items[0].metadata.name}')
kubectl exec "$HEAD" -- ray status
kubectl cp k8s/ray/hetero_probe.py "$HEAD:/tmp/hetero_probe.py"
kubectl exec "$HEAD" -- python /tmp/hetero_probe.py
```

### Measured Results

`ray status` cluster inventory:

- Nodes: `1 headgroup`, `1 jetson`, `1 rtx` (0 pending, 0 recent failures)
- Total resources: `4.0 CPU`, `2.0 GPU`, `1.0 JETSON`, `1.0 RTX`, `6.00 GiB memory`, `1.45 GiB object_store_memory`

`hetero_probe.py` output:

```text
HETEROGENEOUS RAY PROBE
JETSON host=nvidia-lab-ray-jetson-worker-fjnwb ip=10.42.0.75 gpu=Orin (nvgpu)
RTX    host=nvidia-lab-ray-rtx-worker-9dlzf ip=10.42.2.157 gpu=NVIDIA GeForce RTX 5070 Laptop GPU
PASS: JETSON and RTX tasks ran on different nodes
```

### Key Takeaways & Next Action

- Custom Ray resource tags (`{"JETSON": 1}` and `{"RTX": 1}`) reliably route tasks across ARM64 Tegra and AMD64 WSL2 GPU nodes even over a ~324 ms WAN Tailscale underlay.
- Both pods expose their respective GPU (`Orin (nvgpu)` and `NVIDIA GeForce RTX 5070 Laptop GPU`) via the `nvidia` `RuntimeClass`.
- Next step: run a real multi-stage workload (e.g., preprocessing/scoring or fine-tuning pipeline) and write `SPEC-001`.

