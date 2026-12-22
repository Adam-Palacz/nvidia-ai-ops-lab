# Spec Driven Development (SDD) Methodology

To keep a multi-phase, multi-architecture lab reproducible and coherent across
sessions, every non-trivial feature or experiment follows a lightweight
**Spec Driven Development** workflow.

## Workflow

1. **Specify (`docs/specs/<id>-<slug>.md`)**
   - Define the goal, hardware target, constraints (VRAM, architecture, network
     RTT), explicit non-goals, and concrete **acceptance tests** before writing
     manifests or code.
   - Start from [spec-template.md](templates/spec-template.md).
2. **Decide (`docs/adr/<NNNN>-<slug>.md`)**
   - Whenever an implementation encounters a platform constraint or trade-off
     (e.g., Tailscale VXLAN, Gloo vs. NCCL, quantization scheme), record an ADR
     so future work does not re-litigate solved issues.
   - Start from [adr-template.md](templates/adr-template.md).
3. **Implement**
   - Keep code, scripts, and Kubernetes manifests deterministic and secret-free
     (no tokens, kubeconfigs, auth keys, or large binary artifacts in Git).
4. **Verify**
   - Run the acceptance tests defined in the spec on real target hardware
     (never assume cross-arch compatibility without testing).
5. **Log (`docs/experiments/README.md`)**
   - Record measured numbers, software/driver versions, environment conditions
     (e.g., power mode, WAN vs. LAN RTT), and pass/fail status.
   - Start from [experiment-template.md](templates/experiment-template.md).

## Ground Rules

- **Separate verified state from planned architecture.** Never describe a
  planned component as running until its verification test has passed.
- **Pin or record exact versions.** GPU stacks depend tightly on driver, CUDA,
  JetPack, TensorRT, PyTorch, and Ray versions.
- **One vertical slice at a time.** Prefer finishing one end-to-end verifiable
  slice (spec → code → test → log) over starting parallel partial setups.
- **Secrets stay out of Git.** Cluster tokens, kubeconfigs, Tailscale auth
  keys, and API keys are injected at runtime only.

## Pilot extension

For P0–P3 use the [task registry](../../specs/task-registry.json) and the
[pilot runbook](pilot.md). Task IDs link approved requirements to PR evidence.
SpecGate checks the pinned baseline and collects deterministic evidence.
Keep hardware acceptance tests and independent owner review separate.
