# ADR-0004: Build TensorRT Engine Plans Per Target Device and Exclude From Git

- **Date:** 2026-09-23
- **Status:** Accepted
- **Scope:** Inference

## Context

TensorRT serialized engine plans (`.engine`, `.plan`) are compiled for a
specific GPU architecture (SM version), TensorRT version, and CUDA/cuDNN stack.
This lab spans two incompatible GPU architectures (Jetson Orin Ampere/Tegra
with JetPack TensorRT 10.16.2 vs. Legion RTX 5070 Blackwell on WSL2).

Additionally, serialized engines (~22–44 MiB for ResNet18 alone), ONNX weights,
and Nsight Systems `.nsys-rep` files are large binary artifacts that bloat Git
history.

## Decision

- Commit only reproducible **export and build scripts** (`export.py`,
  `scripts/build_engines.sh`) and machine-readable benchmark summaries
  (`benchmarks/results/*.json`).
- Exclude `.engine`, `.plan`, `.onnx`, `.onnx.data`, `.nsys-rep`, and `.sqlite`
  artifacts via `.gitignore`.
- Always build TensorRT engines locally on the target GPU node; never copy an
  engine across Jetson and RTX hardware.

## Alternatives Considered

1. **Track prebuilt `.engine` files in Git / Git LFS** — rejected; engines are
   non-portable across nodes and break on JetPack/TensorRT upgrades.

## Consequences

**Positive:**
- Clean, lightweight repository with reproducible build recipes.
- Prevents silent runtime deserialization failures across mismatched GPU nodes.

**Negative / Trade-offs:**
- Requires a one-time local build step (`./scripts/build_engines.sh`) on each
  target node before starting inference containers.

## Verification / Evidence

- `.gitignore` excludes generated model, engine, and profiling artifacts.
- `inference/resnet18/scripts/build_engines.sh` deterministically builds both
  strict FP32 (`--noTF32`) and FP16 engines on Jetson Orin Nano.
- See [inference/resnet18/README.md](../../inference/resnet18/README.md).
