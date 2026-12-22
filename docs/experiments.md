# AI systems experiment backlog

[Roadmap](../ROADMAP.md) · [Baseline checks](validation-plan.md) · [Compute guide](compute.md)

All entries are planned. Select one ID, define a hypothesis and record a
decision even when the change makes performance worse. A skipped experiment
stays open. Keep the original P1 measurements and P2 protocol intact.

## P2 · What limits LLM throughput?

Start from the single-GPU vLLM baseline. Fix the model, tokenizer, prompt
corpus, sampling, output limit and hardware except for the variable under test.
Run warmups and three measured repetitions per condition. Report TTFT, p95
end-to-end latency, output tokens/s, peak VRAM, errors and per-request time
per output token (last token time minus first, divided by output count minus
one, excluding single-token responses). Keep streaming settings constant.

| ID | Controlled comparison | Evidence and decision |
| --- | --- | --- |
| P2-A | Sweep concurrency 1, 4, 8 and 16 within memory limits. Repeat with short and long inputs at fixed output length. | Plot queue time, TTFT and decode time. Locate the first latency target violation or report the highest tested load. Separate prefill from decode. |
| P2-B | Compare shared and unique prefixes with prefix caching on and off. Reset cache state between conditions. | Estimate KV bytes per token from layers, KV heads, head dimension, dtype and K/V copies. Compare with allocated blocks, hit rate and evictions. Explain PagedAttention allocation overhead. |
| P2-C | Vary the continuous batching token budget under the same arrival trace. Separately compare supported FlashAttention and alternative attention backends. | Capture the actual backend, batch sizes and a GPU trace. Explain queueing versus kernel time. Reject silent backend fallbacks. |
| P2-D | Replay one workload on vLLM, SGLang and TensorRT-LLM where supported. Freeze precision and decoding policy. | Compare steady state and cold start separately. Document conversion time, configuration differences and output checks. Include only engines that pass the same quality floor. |
| P2-E | Compare baseline precision with supported FP8, INT8 and INT4 variants one at a time. | Record weight, activation and KV precision separately. Score a frozen evaluation set, report memory savings and quality delta. |
| P2-F | Toggle speculative decoding with a compatible draft model. | Report acceptance rate, draft overhead, total VRAM and speedup by batch size. Include a workload where the benefit is smallest. |
| P2-G | Compare colocated and disaggregated prefill/decode with the same total GPU count and arrival trace. | Measure KV transfer time and traffic, TTFT and decode tails. State when separation pays for the transfer. Requires independently addressable workers. |

## P3 · Diagnose the first failing layer

Use disposable resources and a healthy control. Follow the [incident format](validation-plan.md)
for every drill and verify recovery with the original workload.

- **P3-A** Replay a bounded long-context workload against a deliberately small
  KV budget. Distinguish admission rejection, queue growth and memory pressure
  using request logs, cache occupancy and GPU memory. Stop at the first limit.
- **P3-B** Give one disposable rank a mismatched world size under a short timeout.
  Correlate timestamps from both ranks. Restore the launch configuration and
  verify the collective result. Distinguish rendezvous from transport failure.
- **P3-C** Replay a latency regression from P2 without revealing the changed
  parameter to the reviewer. Require a trace-backed diagnosis and a rerun.

## P4 · Where does scaling stop?

- **P4-A** Compare one GPU with two using PyTorch DDP and NCCL. Hold global
  batch, seed, optimizer steps and data fixed. Verify reduced gradients and
  parameter agreement against a reference within declared tolerances. Report
  samples/s, communication time and scaling efficiency (speedup / GPU count).
- **P4-B** Compare DDP with FSDP and DeepSpeed ZeRO on a model that fits the
  control. Record sharding stage, peak memory per rank, step time and traffic.
  Run a separate capacity test for larger models.
- **P4-C** Compare tensor and pipeline parallelism on a compatible dense model.
  Record microbatch count, pipeline idle time and communication. For a separate
  MoE workload, vary expert parallelism and measure routing skew and all-to-all
  time. Keep the model fixed within each comparison.
- **P4-D** Launch the same bounded job with Slurm and Ray where available.
  Record resource placement, queue time, worker loss and checkpoint recovery.
  Track scheduler and application retries separately.

## P5–P7 · From traces to a deployment decision

- **P5-A** Align client and server timestamps with DCGM on supported GPUs or
  tegrastats on Jetson. Use Nsight Systems to identify one stall and compare
  a traced and untraced control. Report sampling interval and profiling overhead.
- **P5-B** Trace one request across ingress, queue, model execution and response.
  Validate an alert with P3-A and check for false alarms on healthy traffic.
- **P6-A** Compare fixed replicas and queue-driven autoscaling on identical
  bursts. Predeclare TTFT and error targets. Measure scale-up lag, cold starts,
  dropped requests and time to recover after rolling back a canary.
- **P6-B** Compare a managed GPU Operator deployment with the existing device
  plugin on separate compatible clusters. Verify resource discovery and a CUDA
  smoke test. Document ownership of drivers and cleanup steps.
- **P6-C** Compute total billed cost × 1,000,000 / successful output tokens.
  Include idle time, failed requests, storage and transfer. Report cost per
  successful request meeting the latency target separately. Label estimates.
- **P7-A** Publish a redacted architecture diagram, baseline, one measured
  improvement, one incident and a capacity recommendation. Ask a second
  engineer to reproduce one result and record any discrepancies.

## P8–P11 · Specialist experiments

- **P8-A/B/C** Follow the [network track](compute.md) from simulated routing
  through host and GPU RDMA checks to an inter-node NCCL comparison.
- **P9-A** Implement a fused elementwise operation in CUDA C++ and Triton.
  Test odd sizes, tails and multiple dtypes against PyTorch. Use synchronized
  GPU timings after warmup. Compare effective bandwidth, memory transactions
  and occupancy with Nsight Compute where counters are available.
- **P10-A** Fine-tune the same base model with LoRA and QLoRA using identical
  data splits and update budgets. Compare with the untouched model on held-out
  examples. Record training VRAM, time, cost, adapter loading and serving latency.
- **P10-B** Only after a reliable scoring set exists, compare supervised tuning
  with DPO on preference pairs or GRPO on verifiable tasks. Check for reward
  shortcuts on unseen examples. Keep synthetic training data out of evaluation.
- **P11-A** Export one versioned vision model to ONNX. Build TensorRT engines
  separately on Jetson and RTX. Compare outputs on fixed fixtures, sustained
  latency and thermal behavior. Measure energy per inference only with a
  stated measurement boundary. Disconnect the update source, restore a known
  good artifact locally and rerun the smoke test.

## Run record

Copy this into a report for each run. Keep credentials, raw traces containing
private data and large generated artifacts outside Git.

```markdown
### Experiment ID and date
- Hypothesis, decision threshold and stop condition
- Git SHA, dataset and model revisions, image digest, driver and runtime
- Hardware, topology, placement and verified transport
- Control, changed variable, exact commands and random seeds
- Warmup, sample count, repetitions, per-run metrics and errors
- Correctness checks, limitations and sanitized evidence links
- Estimated and actual spend, cleanup confirmation
- Decision and next test
```
