"""Pin one Ray task to Jetson and one to RTX, then print where they ran.

Run from the Jetson (control-plane), after git pull:

    HEAD=$(sudo k3s kubectl get pod -l ray.io/node-type=head -o jsonpath='{.items[0].metadata.name}')
    sudo k3s kubectl cp k8s/ray/hetero_probe.py "$HEAD":/tmp/hetero_probe.py
    sudo k3s kubectl exec "$HEAD" -- python /tmp/hetero_probe.py
"""

from __future__ import annotations

import os
import socket
import subprocess

import ray


def gpu_name() -> str:
    try:
        return subprocess.check_output(
            [
                "nvidia-smi",
                "--query-gpu=name",
                "--format=csv,noheader",
            ],
            text=True,
            timeout=10,
        ).strip()
    except Exception as exc:  # noqa: BLE001
        return f"unavailable ({exc})"


def probe(label: str) -> dict[str, str]:
    ctx = ray.get_runtime_context()
    return {
        "label": label,
        "hostname": socket.gethostname(),
        "ip": ray.util.get_node_ip_address(),
        "pid": str(os.getpid()),
        "node_id": ctx.get_node_id(),
        "gpu": gpu_name(),
    }


@ray.remote(num_cpus=0.25, resources={"JETSON": 1})
def on_jetson() -> dict[str, str]:
    return probe("JETSON")


@ray.remote(num_cpus=0.25, resources={"RTX": 1})
def on_rtx() -> dict[str, str]:
    return probe("RTX")


def main() -> None:
    ray.init(address="auto")

    jetson, rtx = ray.get([on_jetson.remote(), on_rtx.remote()])

    print("HETEROGENEOUS RAY PROBE")
    for row in (jetson, rtx):
        print(
            f"{row['label']:6} host={row['hostname']} "
            f"ip={row['ip']} gpu={row['gpu']}"
        )

    if jetson["ip"] == rtx["ip"]:
        raise SystemExit("FAIL: both tasks landed on the same node")

    print("PASS: JETSON and RTX tasks ran on different nodes")


if __name__ == "__main__":
    main()
