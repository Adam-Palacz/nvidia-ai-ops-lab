# Incident Report P3-T01: GPU Scheduling Failure (Insufficient `nvidia.com/gpu`)

- **Date:** 2027-01-02
- **Phase / Task:** P3 / `P3-T01` (`NV-010`)
- **Cluster:** Two-node K3s (`adamp` ARM64 control-plane `v1.36.4+k3s1`, `apailegion` AMD64 WSL2 worker `v1.37.2+k3s1`)
- **Disposable Manifest:** [`k8s/incidents/p3-t01-gpu-scheduling.yaml`](../../k8s/incidents/p3-t01-gpu-scheduling.yaml) (namespace `p3-lab`)
- **Outcome:** PASS — healthy control verified, fault reproduced, root cause isolated at `default-scheduler`, recovery verified, `p3-lab` cleaned up.

## 1. Pre-Flight & Healthy Control

Before injecting the fault, `k3s kubectl describe node apailegion` showed
`Capacity: nvidia.com/gpu: 1`, `Allocatable: nvidia.com/gpu: 1`, and
`Allocated: 1` (held by `default/nvidia-lab-ray-rtx-worker-pczg6`). The idle
`nvidia-lab-ray` cluster was removed (`k3s kubectl delete -f k8s/ray/raycluster.yaml`)
to free the GPU (`Allocated: 0 / 0`).

Healthy control (`nvidia.com/gpu: 1` pinned to `apailegion`):

```bash
k3s kubectl apply -f k8s/incidents/p3-t01-gpu-scheduling.yaml
k3s kubectl wait -n p3-lab --for=jsonpath='{.status.phase}'=Succeeded pod/gpu-scheduling-drill --timeout=120s
k3s kubectl logs -n p3-lab pod/gpu-scheduling-drill
```

Observed output:

```text
name, memory.total [MiB], driver_version
NVIDIA GeForce RTX 5070 Laptop GPU, 8151 MiB, 617.71
CUDA device test: PASSED
```

## 2. Fault Injection (Single Variable Changed)

Deleted the completed control pod and re-applied the identical manifest with
only `nvidia.com/gpu` changed from `1` to `2`:

```bash
sed 's/nvidia\.com\/gpu: 1/nvidia.com\/gpu: 2/g' k8s/incidents/p3-t01-gpu-scheduling.yaml | k3s kubectl apply -f -
```

## 3. Symptom

`p3-lab/gpu-scheduling-drill` remained `0/1 Pending` indefinitely with no
assigned node (`NODE: <none>`, `PodScheduled: False`).

## 4. Competing Explanations

1. **Node unavailable / tainted:** `apailegion` is `NotReady` or has an untolerated taint.
2. **NVIDIA Device Plugin failure:** Device plugin DaemonSet stopped advertising `nvidia.com/gpu` on `apailegion` (`Allocatable: 0`).
3. **Existing GPU contention:** Another pod already holds the node's 1 GPU.
4. **Node selector mismatch:** `kubernetes.io/hostname: apailegion` matches no node.
5. **Request exceeds physical node capacity:** Pod requests more GPUs (`2`) than `apailegion` physically advertises (`Allocatable: 1`).

## 5. Decisive Observation

`k3s kubectl describe pod -n p3-lab gpu-scheduling-drill`:

```text
Node-Selectors:              kubernetes.io/hostname=apailegion
Conditions:
  PodScheduled   False
Events:
  Warning  FailedScheduling  8s  default-scheduler
    0/2 nodes are available: 1 Insufficient nvidia.com/gpu,
    1 node(s) didn't match Pod's node affinity/selector.
    no new claims to deallocate, preemption: 0/2 nodes are available:
    2 Preemption is not helpful for scheduling.
```

Combined with `k3s kubectl describe node apailegion`:
- `adamp` failed the `nodeSelector` filter (`1 node(s) didn't match Pod's node affinity/selector`).
- `apailegion` matched the selector, was `Ready`, advertised `Allocatable: nvidia.com/gpu: 1`, and had `Allocated: 0`.
- `2 Preemption is not helpful for scheduling` proves that even evicting all pods on `apailegion` cannot satisfy a 2-GPU request — ruling out hypotheses 1–4.

## 6. Root Cause

First failing layer: **Kubernetes scheduling (`default-scheduler`)** — the pod
requested `nvidia.com/gpu: 2` while pinned via `nodeSelector` to `apailegion`,
which only has `1` physical allocatable GPU (`Allocatable: nvidia.com/gpu: 1`).

## 7. Fix & Recovery Evidence

Deleted the unschedulable pod and restored the original manifest
(`nvidia.com/gpu: 1`):

```bash
k3s kubectl delete pod -n p3-lab gpu-scheduling-drill
k3s kubectl apply -f k8s/incidents/p3-t01-gpu-scheduling.yaml
k3s kubectl wait -n p3-lab --for=jsonpath='{.status.phase}'=Succeeded pod/gpu-scheduling-drill --timeout=120s
k3s kubectl logs -n p3-lab pod/gpu-scheduling-drill
k3s kubectl delete -f k8s/incidents/p3-t01-gpu-scheduling.yaml
```

Observed recovery output:

```text
pod/gpu-scheduling-drill condition met
name, memory.total [MiB], driver_version
NVIDIA GeForce RTX 5070 Laptop GPU, 8151 MiB, 617.71
CUDA device test: PASSED
namespace "p3-lab" deleted
```

## 8. Preventive Check

Add a namespace-scoped Kubernetes `LimitRange` (or admission/CI policy check)
capping per-container `nvidia.com/gpu` at `1` on single-GPU lab clusters, and
pair it with an alert on pods stuck in `Pending` with `FailedScheduling` > 2
minutes so impossible GPU requests fail fast at admission instead of sitting
unscheduled.
