# NVIDIA AI Ops Lab roadmap

Updated 2026-12-22 · Target review 2027-01-08

The first milestone is a reproducible walkthrough of GPU scheduling, inference
performance and failure diagnosis. The milestone ends at P3. A phase closes
when a reviewer can follow the linked evidence and explain its limits.

| Phase | State | Exit criteria |
| --- | --- | --- |
| P0 · Repository audit | In progress | Map existing work to requirements, review gaps with SpecOps and SpecGate, and demonstrate CPU-only CI on a pull request. |
| P1 · GPU and cluster baseline | Historical results available | Review the [TensorRT measurements](inference/resnet18/RESULTS.md) and [K3s runbook](docs/k3s-cluster.md). Record the date and scope of each check. |
| P2 · LLM serving | Planned | Serve one pinned model with vLLM on one GPU. Publish reproducible latency, throughput and memory results for two concurrency levels. |
| P3 · Failure diagnosis | Planned | Reproduce two isolated failures, identify the first failing layer and verify recovery. |
| P4 · Distributed training | Deferred | Run PyTorch DDP on compatible GPUs. Verify gradient synchronization and compare one versus two GPUs with NCCL. |
| P5 · Observability | Deferred | Correlate latency with DCGM on supported GPUs and Jetson telemetry on edge hardware. Validate a bottleneck with a profiler trace. |
| P6 · Production operations | Deferred | Measure scaling under load, then demonstrate recovery and model rollback against declared service targets. |
| P7 · Consulting demo | Deferred | Publish a sanitized architecture walkthrough, benchmark report and incident review that another engineer can reproduce. |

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
