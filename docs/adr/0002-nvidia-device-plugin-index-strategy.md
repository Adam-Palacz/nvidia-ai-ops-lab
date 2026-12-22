# ADR-0002: Use `deviceIDStrategy: index` for NVIDIA Device Plugin

- **Date:** 2026-09-25
- **Status:** Accepted
- **Scope:** GPU Runtime

## Context

Both `adamp` (Jetson Orin Nano, Tegra) and `apailegion` (WSL2, RTX 5070 via
`/dev/dxg`) share a single NVIDIA Device Plugin Helm release to advertise
`nvidia.com/gpu: 1` per node.

With default device ID discovery on Jetson, the Tegra GPU is reported with the
device ID `tegra`, which causes container creation via the CSV injection path
to fail with `unsupported device id: tegra`.

## Decision

Configure the shared Helm values in `k8s/nvidia-device-plugin/values.yaml`
with:
- `runtimeClassName: nvidia`
- `failOnInitError: true`
- `deviceIDStrategy: index`

Do not install a Linux NVIDIA display driver inside WSL2; rely on the Windows
NVIDIA driver projection and install only `nvidia-container-toolkit`
(`scripts/setup-nvidia-runtime.sh`).

## Alternatives Considered

1. **Default UUID / Tegra device ID strategy** — rejected; fails pod startup on
   Jetson with `unsupported device id: tegra`.
2. **Separate Helm releases per node architecture** — rejected for now; adds
   operational complexity when one shared values file works on both nodes.

## Consequences

**Positive:**
- Single consistent Helm configuration works across both Tegra (ARM64) and
  WSL2 RTX (AMD64).
- `failOnInitError: true` surfaces runtime misconfiguration immediately instead
  of silently advertising zero GPUs.

**Negative / Trade-offs:**
- Numeric indexes (`0`, `1`, ...) are less stable than UUIDs on multi-GPU
  hosts where PCI enumeration order could change (not an issue on single-GPU
  nodes, revisit when adding multi-GPU servers).

## Verification / Evidence

- Both `adamp` and `apailegion` advertise `nvidia.com/gpu: 1`.
- Validated by `k8s/jetson-gpu-test.yaml`, `k8s/gpu-test.yaml`, and
  `k8s/pytorch-gpu.yaml`.
- See [k8s/nvidia-device-plugin/README.md](../../k8s/nvidia-device-plugin/README.md).
