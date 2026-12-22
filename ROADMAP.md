# NVIDIA AI Ops Lab roadmap

Updated 2026-12-22 · Target review 2027-01-08

The first milestone is a reproducible walkthrough of GPU scheduling, inference
performance and failure diagnosis. The milestone ends at P3. A phase closes
when a reviewer can follow the linked evidence and explain its limits.

| Phase | State | Exit criteria |
| --- | --- | --- |
| P0 · Repository audit | In progress | Adopt existing SDD conventions with a pinned, deterministic SpecGate pilot, demonstrate CPU-only CI, and review the first P2 implementation PR. |
| P1 · GPU and cluster baseline | Historical results available | Review the [TensorRT measurements](inference/resnet18/RESULTS.md) and [K3s runbook](docs/k3s-cluster.md). Record the date and scope of each check. |
| P2 · LLM serving | Planned | Serve one pinned model with vLLM on one GPU. Publish reproducible latency, throughput and memory results for two concurrency levels. |
| P3 · Failure diagnosis | Planned | Reproduce two isolated failures, identify the first failing layer and verify recovery. |
| P4 · Distributed training | Deferred | Run PyTorch DDP on compatible GPUs. Verify gradient synchronization and compare one versus two GPUs with NCCL. |
| P5 · Observability | Deferred | Correlate latency with DCGM on supported GPUs and Jetson telemetry on edge hardware. Validate a bottleneck with a profiler trace. |
| P6 · Production operations | Deferred | Measure scaling under load, then demonstrate recovery and model rollback against declared service targets. |
| P7 · Consulting demo | Deferred | Publish a sanitized architecture walkthrough, benchmark report and incident review that another engineer can reproduce. |
| P8 · AI networking and HPC | Deferred | Rehearse a fabric failure in simulation. On two physical hosts verify the RDMA path and compare collective performance with sockets. Report InfiniBand and RoCE separately. |
| P9 · GPU kernels | Deferred | Check a CUDA and a Triton kernel against a reference and explain performance with measured memory traffic. |
| P10 · Post-training | Deferred | Compare LoRA and QLoRA on a held-out task, including serving quality, memory and cost. |
| P11 · Edge deployment | Deferred | Deploy the same model revision on Jetson and RTX, verify output parity within tolerance and demonstrate offline rollback. |

## Implementation entry

See the [pilot runbook](docs/sdd/pilot.md) and [task registry](specs/task-registry.json).
After owner approval of the setup baseline, start P0-T03 (CPU CI), then
P2-T01 (vLLM smoke test). P0-T04 accompanies that first P2 PR and P0-T05
records pilot observations. Neither full SpecOps migration nor semantic
SpecGate benchmark improvement blocks implementation.

## Deep dives after the first milestone

The [experiment backlog](docs/experiments.md) expands P2 into LLM optimization,
P3 into full-stack diagnosis, P4 into parallelism, P5 into profiling and P6
into production economics. Only the [original P0–P3 checks](docs/validation-plan.md)
count toward January 8. The extra experiments are optional until selected.

Choose one question at a time. Start with P2-A and P5-A on one GPU. Use a
single multi-GPU host for P4-A before attempting P8-C across hosts. P8-A can
run independently. P7 packages verified results as they become available.
The [compute guide](docs/compute.md) defines prerequisites and stop conditions.

## Milestone schedule

| Window | Deliverable |
| --- | --- |
| Dec 21–23, 2026 | Inventory repository evidence and define P0 checks. |
| Dec 23–27 | Review P1 offline. Trace a request from pod scheduling to GPU execution and explain the networking decisions. |
| Dec 28–31 | Run P2 and save the benchmark commands and results. |
| Jan 1–4, 2027 | Run P3 and write two incident reports. |
| Jan 5–7 | Rehearse a system design review and a live diagnosis. Check every performance claim against the evidence. |
| Jan 8 | Review P0–P3, including unresolved gaps and hardware constraints. |

Use the [validation plan](docs/validation-plan.md) to track individual checks.
Keep the original ResNet18 measurements as the P1 baseline. If the cluster
is offline, record the skipped checks and run P2 on a compatible standalone
GPU if available. A standalone run only validates that host.
