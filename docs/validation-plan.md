# P0–P3 validation plan

[Roadmap](../ROADMAP.md) · [Cluster runbook](k3s-cluster.md)

This checklist defines the January 8 scope. The additional P2 and P3
[experiments](experiments.md) are follow-ups. Consult the [compute guide](compute.md)
before moving a test off the local cluster.

A checked item indicates documented evidence. Historical results retain their
original dates. For new runs, record the date, Git revision, host, command,
expected result, observed result and a link to sanitized output.

## P0 · Audit the existing repository

- [x] P0.1 Identify the existing measurements, deployment instructions and known limits in P1 below.
- [ ] P0.2 Use SpecOps to capture the existing requirements and map each to a file, check and acceptance criterion. Preserve gaps as open tasks.
- [ ] P0.3 Add CPU-only CI for relative Markdown links, shell syntax and Kubernetes manifest validation. Link a passing run and show that a deliberately invalid fixture fails.
- [ ] P0.4 Use SpecGate to review the requirement-to-evidence mapping independently. Record missing evidence and the disposition of each finding.

SpecOps and SpecGate integration is planned. The checklist can be reviewed
manually while those integrations are pending. CI cannot verify device access.

## P1 · Review the baseline

- [x] P1.1 [Jetson benchmark, 2026-09-23](../inference/resnet18/RESULTS.md). At batch 1 and one stream, strict FP32 delivered 291.5 QPS and FP16 delivered 1106.7 QPS (3.80×). At four FP16 streams throughput reached 1402.4 QPS while p95 latency rose from 0.947 to 3.070 ms. These are engine measurements. Measure HTTP separately.
- [x] P1.2 [Cluster checks, 2026-09-25](k3s-cluster.md). Review Tailscale under Flannel VXLAN, bidirectional pod traffic, [GPU allocation](../k8s/nvidia-device-plugin/README.md) and per-node CUDA checks.
- [x] P1.3 [Two-rank Gloo test](../k8s/distributed/gloo-cross-node-test.yaml). CPU tensors reduced to 3.0. The Jetson NCCL attempt failed during NVML discovery before the remote rank reported a transport error. GPU gradient synchronization remains unverified.
- [ ] P1.4 Rehearse the architecture and explain why the network fix and NCCL failure are separate issues. Log which checks were rerun and which rely on historical evidence.

## P2 · Benchmark a single vLLM endpoint

- [ ] P2.1 Check available VRAM and runtime compatibility on the RTX worker or another supported GPU. Pin the model revision, tokenizer, dtype, vLLM version, driver, CUDA runtime and context limit. Save the launch command and verify one streaming completion.
- [ ] P2.2 Use the same prompt set and sampling settings for both runs. Target 128 input and 64 output tokens, record actual lengths and keep the cache policy fixed. Warm up with 10 requests, then measure 100 requests at each concurrency level (1 and 4). Repeat three times.
- [ ] P2.3 Publish per-run results, client command, measurement boundaries and failure counts. Explain one observed trade-off and a follow-up test.

| Run | Concurrency | Successful / attempted | TTFT p50 / p95 (ms) | End-to-end p95 (ms) | Output tokens/s | Peak VRAM (MiB) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Pending | 1 | — | — | — | — | — |
| Pending | 4 | — | — | — | — | — |

Measure time to first token (TTFT) at the streaming client. Divide total
successful output tokens by wall time from the first measured request to the
last completion. Exclude warmup and report errors separately. Never compare
token throughput directly with ResNet18 QPS.

## P3 · Diagnose and recover

Use disposable workloads in a dedicated lab namespace. Capture a healthy
control first. Change one variable per drill and remove test resources afterward.

- [ ] P3.1 **Scheduling.** Pin a test pod to a known one-GPU node and request two GPUs. Inspect pod events and node allocatable resources. Confirm the scheduler reports insufficient GPU capacity. Restore the original request and verify the CUDA control succeeds.
- [ ] P3.2 **Service routing.** Change the selector on a disposable Service to an unmatched label. Compare EndpointSlices, pod readiness and direct pod versus Service requests. Restore the selector and verify the original request through the Service.

For each incident, record the symptom, competing explanations, decisive
observation, root cause, fix and recovery evidence. Include one preventive
check. Mark a drill blocked if its healthy control fails.

## Review

- [ ] Walk through the architecture in five minutes, including the limits of the hardware.
- [ ] Defend one benchmark conclusion and diagnose one incident from logs without reading the solution.
