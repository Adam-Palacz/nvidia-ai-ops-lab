# Requirements for the P0–P3 pilot

The [validation plan](../validation-plan.md) defines the milestones and
measurement protocol. The identifiers below bind its checks to SpecGate.
These requirements are proposed until their baseline is independently reviewed
and approved.

| Requirement | Acceptance evidence |
| --- | --- |
| NV-001 | Link the historical benchmark, cluster runbook and Gloo CPU collective. Keep their dates and limitations. |
| NV-002 | A versioned task-to-requirement map resolves each P0–P3 ID against the owner-approved commit using the pinned SpecGate build. Reject an unknown ID. |
| NV-003 | CPU CI checks relative Markdown links, shell syntax and Kubernetes manifests. Record a passing run and a deliberately invalid fixture rejected by its intended check. No GPU claim. |
| NV-004 | On a real implementation PR collect deterministic evidence from the approved baseline and exact candidate SHA. Report missing evidence, flag protected path changes and explicitly retain UNVERIFIED where coverage is unknown. |
| NV-005 | Record elapsed work/review time, findings confirmed or rejected, missed known issues and whether the tools helped. No causal productivity claim from one run. |
| NV-006 | Explain the topology, TensorRT baseline and Gloo/NCCL distinction. Mark historical versus rerun evidence. |
| NV-007 | Pin model revision, tokenizer, dtype, vLLM version, context limit and runtime. Record GPU VRAM/driver. Reproduce one successful streaming completion on compatible hardware. If offline, prepare commands and mark the run blocked. |
| NV-008 | Record three repetitions of the 100-request, concurrency 1/4 benchmark after warmup, with actual token lengths, TTFT, end-to-end p95, output tokens/s, peak VRAM and failures as defined in the validation plan. |
| NV-009 | Publish raw per-run metrics or sanitized evidence, exact commands and limitations, and explain one measured trade-off. Keep throughput types separate. |
| NV-010 | On disposable resources reproduce insufficient GPU scheduling capacity relative to a healthy control; record events, root cause, restoration and recovery. |
| NV-011 | Reproduce an unmatched Service selector; inspect EndpointSlices, readiness and connectivity; restore routing and verify recovery. |
