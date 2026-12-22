# ADR-0003: Use Gloo Instead of NCCL for Mixed Jetson/RTX Distributed Jobs

- **Date:** 2026-09-25
- **Status:** Accepted
- **Scope:** Distributed Compute

## Context

We attempted cross-node PyTorch distributed collective communication
(`all_reduce`) between the Jetson Orin Nano (`adamp`) and Legion RTX 5070
(`apailegion`) using `nvcr.io/nvidia/pytorch:26.08-py3` (NCCL 2.30.7).

NCCL communicator initialization failed on the Jetson during NVML topology
discovery:

```text
nvmlDeviceGetP2PStatus(0,0,NVML_P2P_CAPS_INDEX_READ) failed: Not Supported
```

Setting `NCCL_P2P_DISABLE=1` did not resolve the issue because the failure occurs
during NVML P2P capability probing before transport selection. The RTX rank
subsequently failed with a remote-process error solely because the Jetson rank
had exited.

## Decision

- Use **Gloo over TCP** (`backend="gloo"`) for mixed Jetson/RTX distributed
  PyTorch validation and collectives in this lab.
- Reserve **NCCL** strictly for homogeneous or NVIDIA-supported multi-GPU
  platforms (e.g., cloud GPU instances or multi-GPU workstations in Phase 02+).
- Validate CUDA execution independently per node.

## Alternatives Considered

1. **NCCL with `NCCL_P2P_DISABLE=1`** — rejected; fails during NVML topology
   discovery on Jetson Orin.
2. **Dropping cross-node PyTorch collectives altogether** — rejected; Gloo still
   validates Kubernetes service rendezvous, cross-arch PyTorch images, and
   Flannel pod networking.

## Consequences

**Positive:**
- Reproducible cross-node `all_reduce` passes cleanly across ARM64 and AMD64
  nodes (`1.0 + 2.0 = 3.0`).
- Clear separation between networking/orchestration issues and platform NCCL
  support limits.

**Negative / Trade-offs:**
- Cross-node collectives run on CPU tensors over TCP, not GPU-direct RDMA or
  NVLink; not representative of high-throughput GPU DDP scaling.

## Verification / Evidence

- `k8s/distributed/gloo-cross-node-test.yaml` passed (`DISTRIBUTED TEST: PASSED`)
  across `adamp` (rank 0) and `apailegion` (rank 1).
- See [docs/k3s-cluster.md](../k3s-cluster.md#distributed-pytorch-validation).
