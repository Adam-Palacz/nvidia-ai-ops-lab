# Compute selection and network validation

[Roadmap](../ROADMAP.md) · [Experiments](experiments.md)

Use the smallest environment that can answer the question. These are candidate
environments. Availability, quota, price and access have not been verified for
any account. No paid resources are required to review the plan.

| Question | First choice | Qualification |
| --- | --- | --- |
| Can the workload run and fit? | Local RTX 5070 or a single [Brev GPU instance](https://docs.nvidia.com/brev/concepts/gpu-instances) | Check VRAM, driver, runtime, model support and profiling permissions. Record WSL limitations. |
| Does the edge build work? | Jetson and RTX | Build per target. Retain the [Gloo CPU control](k3s-cluster.md) for cross-node connectivity. |
| Does a collective scale within a host? | Compatible two-GPU host via Brev or another provider | Inspect GPU placement and PCIe/NVLink topology. Two GPUs alone provide no evidence of inter-host RDMA. |
| Do routing and failover work? | [NVIDIA DSX Air](https://docs.nvidia.com/dsx-air/) | Pick an available simulation with redundant paths. Restrict conclusions to simulated behavior. |
| Does NCCL use physical InfiniBand? | Two hosts in one [Nebius GPU cluster](https://docs.nebius.com/compute) or [Azure ND H100 v5](https://learn.microsoft.com/en-us/azure/virtual-machines/sizes/gpu-accelerated/ndh100v5-series) VMs in one scale set | Confirm eligible VM types, fabric placement, RDMA device exposure and provider-supported images. Azure's example uses eight H100s per VM. Budget for both VMs even when testing one rank each. |
| Does the same workload scale over RoCE? | Two hosts on a provider-confirmed RoCE fabric | Check Ethernet link layer, RoCE mode, GID and counters. Record which congestion controls are visible. Keep results separate from native InfiniBand. |

## Before starting a paid run

1. Prepare the image, pinned workload, commands, expected outputs and report
   locally. Test launch and cleanup on a cheap control where feasible.
2. Confirm region, quota, simultaneous host availability, minimum billing unit,
   accelerator count, topology, storage, egress and permissions. A Brev listing
   qualifies for P8 only if the underlying offer meets the same fabric checks.
3. Set a spend ceiling and expiry. Estimate all nodes × billed hours × node
   rate plus storage and transfer. Include provisioning and teardown time.
   Use automatic termination where supported and a separate reminder.
4. Stop early if hardware or transport checks fail. Save the evidence, release
   compute, remove unused disks and snapshots, then verify billing state.

## P8-A · Simulated control plane

In DSX Air select or build a small Ethernet leaf-spine topology with two paths.
Save the topology, routing configuration, BGP neighbors, next hops and a
baseline connectivity test. Disable one lab uplink, observe route withdrawal
and the surviving path, restore it and confirm convergence. Record the
before/after route tables. If the selected image lacks a feature, mark that
step blocked. Simulation cannot establish physical link speed, RDMA throughput
or GPUDirect behavior.

## P8-B · Identify the fabric and memory path

On each allocated host, repeat inside the workload container if applicable.
Use provider-approved diagnostic tools. Record missing tools as unknowns.

```bash
nvidia-smi -L
nvidia-smi topo -m
rdma link show
ibv_devices
ibv_devinfo
```

Record host placement, GPU-to-NIC affinity, active port, link layer and
provider fabric type. For native InfiniBand check the active port and subnet
information. For RoCE verify the Ethernet device and matching GID selection.
An mlx5 device name or an installed verbs library alone proves neither.

Follow [NVIDIA's NCCL network diagnostics](https://docs.nvidia.com/deeplearning/nccl/user-guide/docs/troubleshooting/networking_troubleshooting.html).
On an isolated pair, identify the appropriate device separately on each host.
Use matching perftest versions and flags. Run the server first, then the
client against the private peer address. Repeat with GPU buffers only if the
installed build supports CUDA and the provider exposes the required path.

```bash
# Server on host A, with HCA set to its verified local device
ib_write_bw -d "$HCA"
# Client on host B, with its own HCA and the address of A
ib_write_bw -d "$HCA" "$PEER"
```

For the GPU-buffer run add `--use_cuda=0` on both sides before any peer
address, after checking the local GPU mapping. Record message sizes, units,
port counters and errors. A working host-buffer test does not establish
GPUDirect RDMA. If GPU buffers fail, retain the host result and investigate
driver, DMA-BUF or peer-memory support before claiming GPU-direct transfers.

## P8-C · Prove the NCCL data path

1. Use a provider-supported launcher and an MPI-enabled
   [nccl-tests](https://github.com/NVIDIA/nccl-tests) build. Start with one
   rank per host and one GPU per rank. Confirm distinct hosts in the logs.
2. Run `all_reduce_perf -b 8 -e 128M -f 2 -g 1` with
   `NCCL_DEBUG=INFO` and `NCCL_DEBUG_SUBSYS=INIT,NET,GRAPH` exported to
   every rank. Save selected network plugin, devices, channels, any GDR
   indications, correctness errors, latency, algbw and busbw by message size.
3. Repeat with an explicit socket control using `NCCL_NET=Socket` where
   supported. Verify the logs for both runs. Bootstrap TCP messages alone
   cannot identify the collective data path. Keep placement, rank count and
   message sizes fixed. Record any interface differences and repeat three times.
4. Accept a fabric comparison only with zero correctness errors, matching
   topology records and transport evidence from logs and counters. A shared
   verbs backend can serve both RoCE and InfiniBand. Mark any silent fallback
   inconclusive. Keep single-pair results distinct from full-node bandwidth.
5. If capacity permits, repeat with all GPUs per host, then use the P4-A
   workload to test whether communication savings improve training step time.
   Report the measured bottleneck even when the application sees no speedup.
