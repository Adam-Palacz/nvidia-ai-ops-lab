#!/usr/bin/env python3
"""Send one streaming completion to a vLLM OpenAI-compatible endpoint.

P2-T01 smoke test: prints tokens as they stream from the server, proving a
single successful streaming completion. Standard-library only (no deps).

Usage:
    python3 client.py [--base http://localhost:8000] [--model <name>]
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.request

PROMPT = "In one short sentence, what is a GPU?"


def stream_completion(base: str, model: str) -> None:
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": PROMPT}],
        "max_tokens": 64,
        "temperature": 0.0,
        "stream": True,
    }
    req = urllib.request.Request(
        f"{base}/v1/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    n_tokens = 0
    out: list[str] = []
    saw_done = False

    with urllib.request.urlopen(req, timeout=180) as resp:
        print(f"HTTP {resp.status}", file=sys.stderr)
        for raw in resp:
            line = raw.decode("utf-8").strip()
            if not line.startswith("data:"):
                continue
            data = line[len("data:"):].strip()
            if data == "[DONE]":
                saw_done = True
                break
            chunk = json.loads(data)
            delta = chunk["choices"][0].get("delta", {})
            content = delta.get("content")
            if content:
                n_tokens += 1
                out.append(content)
                sys.stdout.write(content)
                sys.stdout.flush()

    print()
    text = "".join(out)
    print(f"\n[client] tokens={n_tokens} text={text!r}", file=sys.stderr)

    if not saw_done:
        raise SystemExit("FAIL: stream ended before [DONE]")

    if not text:
        raise SystemExit("FAIL: no completion tokens received")


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://localhost:8000")
    parser.add_argument("--model", default="Qwen/Qwen2.5-0.5B-Instruct")
    args = parser.parse_args()

    t0 = time.monotonic()
    stream_completion(args.base, args.model)
    wall = time.monotonic() - t0
    print(f"[client] wall={wall:.2f}s", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
