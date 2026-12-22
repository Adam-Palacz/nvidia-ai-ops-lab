# ADR-0001: Use Tailscale (`tailscale0`) as Flannel VXLAN Underlay

- **Date:** 2026-09-25
- **Status:** Accepted
- **Scope:** Networking

## Context

The K3s cluster joins an ARM64 Jetson Orin Nano control-plane (`adamp`) and an
AMD64 Ubuntu 24.04 WSL2 worker (`apailegion`).

When Flannel VXLAN was first configured directly over the LAN:
- Both nodes created valid routes, FDB entries, and `flannel.1` interfaces.
- The Jetson transmitted UDP 8472 VXLAN frames toward the Windows host LAN IP.
- Those inbound UDP 8472 packets never arrived on any WSL interface, even with
  Windows and Hyper-V firewall allowances and the WSL firewall temporarily
  disabled for diagnosis.

The Flannel `host-gw` backend was also tested conceptually and rejected because
WSL mirrored networking does not act as a standard L3 router for remote pod
CIDRs.

## Decision

Bind K3s node communication and Flannel VXLAN explicitly to the Tailscale
interface (`tailscale0`):
- Control-plane (`scripts/bootstrap-k3s-server.sh`): `flannel-backend: vxlan`,
  `flannel-iface: tailscale0`, `node-ip`, `advertise-address`, and `tls-san`
  set dynamically to the node's Tailscale IPv4.
- Agent (`scripts/join-k3s-agent.sh`): joins via the server's Tailscale IPv4
  with `--node-ip <tailscale-ip>` and `--flannel-iface tailscale0`.

## Alternatives Considered

1. **Direct Flannel VXLAN over LAN** — rejected; inbound UDP 8472 is dropped
   before reaching WSL2.
2. **Flannel `host-gw` over LAN** — rejected; requires L3 routing through WSL
   mirrored networking.

## Consequences

**Positive:**
- Stable bidirectional pod-to-pod and node-to-node networking across LAN and
  remote WAN links (including geographically separated nodes).
- Encrypted WireGuard transport by default without manual VPN management.

**Negative / Trade-offs:**
- Cluster reachability depends on `tailscaled` and Tailscale authentication.
- Adds WireGuard encapsulation overhead on top of VXLAN; WAN RTT (~300+ ms
  across continents) affects latency-sensitive distributed control planes.
- Observed `CONNMARK --nfmask` Tailscale warning on Jetson still needs review
  before treating the setup as production-like.

## Verification / Evidence

- LAN validation (2026-09-25): ~9 ms cross-node pod ping; bidirectional
  `iperf3` via `k8s/networking/cross-node-test.yaml` reached ~164 Mbit/s
  forward and ~132 Mbit/s reverse over Wi-Fi.
- See [docs/k3s-cluster.md](../k3s-cluster.md).
