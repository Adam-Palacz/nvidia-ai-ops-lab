# Architecture Decision Records (ADR)

This directory tracks irreversible or hard-to-reverse technical decisions made
in **NVIDIA AI Ops Lab**, anchored in observed hardware and software behavior.

Use [docs/sdd/templates/adr-template.md](../sdd/templates/adr-template.md) when
adding a new ADR.

| ID | Title | Status | Scope |
|---|---|---|---|
| [ADR-0001](0001-tailscale-vxlan-underlay.md) | Use Tailscale (`tailscale0`) as Flannel VXLAN underlay | Accepted | Networking |
| [ADR-0002](0002-nvidia-device-plugin-index-strategy.md) | Use `deviceIDStrategy: index` for NVIDIA Device Plugin | Accepted | GPU Runtime |
| [ADR-0003](0003-gloo-over-nccl-for-mixed-jetson-rtx.md) | Use Gloo instead of NCCL for mixed Jetson/RTX PyTorch distributed jobs | Accepted | Distributed Compute |
| [ADR-0004](0004-per-device-tensorrt-engines.md) | Build TensorRT engine plans per target device and exclude them from Git | Accepted | Inference |
