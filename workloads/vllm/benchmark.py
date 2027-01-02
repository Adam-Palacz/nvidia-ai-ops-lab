#!/usr/bin/env python3
"""Controlled streaming benchmark for a single vLLM OpenAI-compatible endpoint.

Implements the P2-T02 / NV-008 measurement protocol from docs/validation-plan.md:
- Fixed prompt (~128 input tokens with Qwen2.5 chat template) and sampling
  (temperature=0.0, max_tokens=64, stream=True, include_usage=True).
- Warmup requests excluded from all reported timings and throughput.
- Measured runs at configurable concurrency levels (default: 1 and 4) and
  repetitions (default: 3 x 100 requests per concurrency level).
- Client-side TTFT (first content token), end-to-end latency (to [DONE]),
  aggregate output tokens/s over measured wall time, peak VRAM via nvidia-smi,
  and separate error reporting.

Standard-library only (no external dependencies).
"""

from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

# ~95 words; with Qwen2.5-0.5B-Instruct chat template this targets ~128 prompt
# tokens. Exact prompt_tokens and completion_tokens are always recorded from
# vLLM's streaming usage payload.
DEFAULT_PROMPT = (
    "You are an AI infrastructure engineer reviewing a single-GPU LLM serving "
    "deployment. Explain clearly how prefill and decode phases differ on a "
    "modern NVIDIA GPU with limited VRAM. Cover compute intensity versus "
    "memory bandwidth, how paged KV cache blocks allocate memory as sequence "
    "length grows, why continuous batching increases aggregate output tokens "
    "per second while raising time to first token under concurrency, and what "
    "metrics you inspect first when diagnosing latency regressions in "
    "production. Provide a structured, concise technical answer."
)


@dataclass
class RequestResult:
    request_index: int
    ok: bool
    http_status: int | None
    start_ts: float
    end_ts: float
    ttft_ms: float | None
    e2e_ms: float
    prompt_tokens: int | None
    completion_tokens: int
    usage_source: str
    error: str | None = None


def percentile(values: list[float], pct: float) -> float | None:
    """Linear-interpolation percentile (0 <= pct <= 100)."""
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    rank = (pct / 100.0) * (len(ordered) - 1)
    lo = math.floor(rank)
    hi = math.ceil(rank)
    if lo == hi:
        return ordered[lo]
    frac = rank - lo
    return ordered[lo] + (ordered[hi] - ordered[lo]) * frac


class VramSampler:
    """Periodically polls nvidia-smi for peak GPU memory usage in MiB."""

    def __init__(self, interval_s: float = 0.25, gpu_index: int = 0) -> None:
        self.interval_s = interval_s
        self.gpu_index = gpu_index
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.samples_mib: list[int] = []

    def _query_once(self) -> int | None:
        try:
            out = subprocess.check_output(
                [
                    "nvidia-smi",
                    f"--id={self.gpu_index}",
                    "--query-gpu=memory.used",
                    "--format=csv,noheader,nounits",
                ],
                stderr=subprocess.DEVNULL,
                text=True,
                timeout=2.0,
            )
            line = out.strip().splitlines()[0].strip()
            return int(float(line))
        except Exception:
            return None

    def _loop(self) -> None:
        while not self._stop.is_set():
            val = self._query_once()
            if val is not None:
                self.samples_mib.append(val)
            self._stop.wait(self.interval_s)

    def start(self) -> None:
        self.samples_mib = []
        self._stop.clear()
        first = self._query_once()
        if first is not None:
            self.samples_mib.append(first)
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def stop(self) -> int | None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
        return max(self.samples_mib) if self.samples_mib else None


def run_single_request(
    base_url: str,
    model: str,
    prompt: str,
    max_tokens: int,
    ignore_eos: bool,
    timeout_s: float,
    request_index: int,
) -> RequestResult:
    payload: dict[str, object] = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": max_tokens,
        "temperature": 0.0,
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    if ignore_eos:
        payload["ignore_eos"] = True

    req = urllib.request.Request(
        f"{base_url.rstrip('/')}/v1/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )

    start_ts = time.monotonic()
    first_token_ts: float | None = None
    chunk_tokens = 0
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    saw_done = False
    status: int | None = None

    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            status = resp.status
            for raw in resp:
                line = raw.decode("utf-8").strip()
                if not line.startswith("data:"):
                    continue
                data = line[len("data:") :].strip()
                if data == "[DONE]":
                    saw_done = True
                    break
                chunk = json.loads(data)
                usage = chunk.get("usage")
                if isinstance(usage, dict):
                    if usage.get("prompt_tokens") is not None:
                        prompt_tokens = int(usage["prompt_tokens"])
                    if usage.get("completion_tokens") is not None:
                        completion_tokens = int(usage["completion_tokens"])
                choices = chunk.get("choices") or []
                if choices:
                    delta = choices[0].get("delta") or {}
                    content = delta.get("content")
                    if content:
                        if first_token_ts is None:
                            first_token_ts = time.monotonic()
                        chunk_tokens += 1
        end_ts = time.monotonic()
    except urllib.error.HTTPError as exc:
        end_ts = time.monotonic()
        return RequestResult(
            request_index=request_index,
            ok=False,
            http_status=exc.code,
            start_ts=start_ts,
            end_ts=end_ts,
            ttft_ms=None,
            e2e_ms=(end_ts - start_ts) * 1000.0,
            prompt_tokens=prompt_tokens,
            completion_tokens=0,
            usage_source="none",
            error=f"HTTPError {exc.code}: {exc.reason}",
        )
    except Exception as exc:
        end_ts = time.monotonic()
        return RequestResult(
            request_index=request_index,
            ok=False,
            http_status=status,
            start_ts=start_ts,
            end_ts=end_ts,
            ttft_ms=None,
            e2e_ms=(end_ts - start_ts) * 1000.0,
            prompt_tokens=prompt_tokens,
            completion_tokens=0,
            usage_source="none",
            error=f"{type(exc).__name__}: {exc}",
        )

    if completion_tokens is not None:
        out_tokens = completion_tokens
        usage_source = "server_usage"
    else:
        out_tokens = chunk_tokens
        usage_source = "chunk_count"

    e2e_ms = (end_ts - start_ts) * 1000.0
    ttft_ms = (
        (first_token_ts - start_ts) * 1000.0 if first_token_ts is not None else None
    )

    if not saw_done:
        return RequestResult(
            request_index=request_index,
            ok=False,
            http_status=status,
            start_ts=start_ts,
            end_ts=end_ts,
            ttft_ms=ttft_ms,
            e2e_ms=e2e_ms,
            prompt_tokens=prompt_tokens,
            completion_tokens=out_tokens,
            usage_source=usage_source,
            error="stream ended before [DONE]",
        )

    if first_token_ts is None or out_tokens <= 0:
        return RequestResult(
            request_index=request_index,
            ok=False,
            http_status=status,
            start_ts=start_ts,
            end_ts=end_ts,
            ttft_ms=None,
            e2e_ms=e2e_ms,
            prompt_tokens=prompt_tokens,
            completion_tokens=out_tokens,
            usage_source=usage_source,
            error="no completion tokens received",
        )

    return RequestResult(
        request_index=request_index,
        ok=True,
        http_status=status,
        start_ts=start_ts,
        end_ts=end_ts,
        ttft_ms=ttft_ms,
        e2e_ms=e2e_ms,
        prompt_tokens=prompt_tokens,
        completion_tokens=out_tokens,
        usage_source=usage_source,
        error=None,
    )


def execute_batch(
    base_url: str,
    model: str,
    prompt: str,
    max_tokens: int,
    ignore_eos: bool,
    timeout_s: float,
    num_requests: int,
    concurrency: int,
) -> tuple[list[RequestResult], float]:
    """Run num_requests with a fixed concurrency pool; return (results, wall_s)."""
    results: list[RequestResult] = []
    wall_start = time.monotonic()
    with ThreadPoolExecutor(max_workers=concurrency) as pool:
        futures = [
            pool.submit(
                run_single_request,
                base_url,
                model,
                prompt,
                max_tokens,
                ignore_eos,
                timeout_s,
                idx,
            )
            for idx in range(num_requests)
        ]
        for fut in as_completed(futures):
            results.append(fut.result())
    wall_end = time.monotonic()
    results.sort(key=lambda r: r.request_index)
    # Use the tightest measured span from first request start to last completion.
    if results:
        wall_s = max(r.end_ts for r in results) - min(r.start_ts for r in results)
    else:
        wall_s = wall_end - wall_start
    return results, max(wall_s, 1e-9)


def summarize_run(
    run_id: str,
    concurrency: int,
    repetition: int,
    results: list[RequestResult],
    wall_s: float,
    peak_vram_mib: int | None,
) -> dict[str, object]:
    attempted = len(results)
    ok_results = [r for r in results if r.ok]
    failed_results = [r for r in results if not r.ok]

    ttfts = [r.ttft_ms for r in ok_results if r.ttft_ms is not None]
    e2es = [r.e2e_ms for r in ok_results]
    prompt_lens = [r.prompt_tokens for r in ok_results if r.prompt_tokens is not None]
    comp_lens = [r.completion_tokens for r in ok_results]
    total_out_tokens = sum(comp_lens)

    return {
        "run_id": run_id,
        "concurrency": concurrency,
        "repetition": repetition,
        "attempted": attempted,
        "successful": len(ok_results),
        "failed": len(failed_results),
        "errors": [r.error for r in failed_results],
        "wall_s": round(wall_s, 4),
        "total_output_tokens": total_out_tokens,
        "output_tokens_per_s": round(total_out_tokens / wall_s, 2) if ok_results else 0.0,
        "ttft_p50_ms": round(percentile(ttfts, 50.0), 2) if ttfts else None,
        "ttft_p95_ms": round(percentile(ttfts, 95.0), 2) if ttfts else None,
        "e2e_p50_ms": round(percentile(e2es, 50.0), 2) if e2es else None,
        "e2e_p95_ms": round(percentile(e2es, 95.0), 2) if e2es else None,
        "prompt_tokens_min": min(prompt_lens) if prompt_lens else None,
        "prompt_tokens_mean": round(sum(prompt_lens) / len(prompt_lens), 2) if prompt_lens else None,
        "prompt_tokens_max": max(prompt_lens) if prompt_lens else None,
        "completion_tokens_min": min(comp_lens) if comp_lens else None,
        "completion_tokens_mean": round(sum(comp_lens) / len(comp_lens), 2) if comp_lens else None,
        "completion_tokens_max": max(comp_lens) if comp_lens else None,
        "usage_sources": sorted({r.usage_source for r in ok_results}),
        "peak_vram_mib": peak_vram_mib,
    }


def format_markdown_table(summaries: list[dict[str, object]]) -> str:
    lines = [
        "| Run | Concurrency | Successful / attempted | TTFT p50 / p95 (ms) | End-to-end p95 (ms) | Output tokens/s | Peak VRAM (MiB) |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for s in summaries:
        ttft = (
            f"{s['ttft_p50_ms']:.2f} / {s['ttft_p95_ms']:.2f}"
            if s["ttft_p50_ms"] is not None and s["ttft_p95_ms"] is not None
            else "—"
        )
        e2e = f"{s['e2e_p95_ms']:.2f}" if s["e2e_p95_ms"] is not None else "—"
        vram = str(s["peak_vram_mib"]) if s["peak_vram_mib"] is not None else "—"
        lines.append(
            f"| {s['run_id']} | {s['concurrency']} | {s['successful']} / {s['attempted']} "
            f"| {ttft} | {e2e} | {s['output_tokens_per_s']:.2f} | {vram} |"
        )
    return "\n".join(lines)


def run_benchmark(
    base_url: str,
    model: str,
    prompt: str,
    max_tokens: int,
    ignore_eos: bool,
    timeout_s: float,
    warmup: int,
    requests_per_run: int,
    concurrencies: list[int],
    repetitions: int,
    sample_vram: bool = True,
    gpu_index: int = 0,
    progress_stream=sys.stderr,
) -> dict[str, object]:
    warmup_summary: dict[str, object] | None = None
    if warmup > 0:
        print(f"[benchmark] warmup: {warmup} requests (concurrency=1)...", file=progress_stream)
        warmup_results, warmup_wall = execute_batch(
            base_url=base_url,
            model=model,
            prompt=prompt,
            max_tokens=max_tokens,
            ignore_eos=ignore_eos,
            timeout_s=timeout_s,
            num_requests=warmup,
            concurrency=1,
        )
        warmup_ok = sum(1 for r in warmup_results if r.ok)
        warmup_summary = {
            "attempted": warmup,
            "successful": warmup_ok,
            "failed": warmup - warmup_ok,
            "wall_s": round(warmup_wall, 4),
        }
        print(
            f"[benchmark] warmup done: {warmup_ok}/{warmup} ok in {warmup_wall:.2f}s",
            file=progress_stream,
        )
        if warmup_ok == 0:
            sample_err = next((r.error for r in warmup_results if not r.ok), "unknown")
            raise SystemExit(
                f"FAIL: all warmup requests failed (first error: {sample_err}); aborting benchmark"
            )

    runs: list[dict[str, object]] = []
    raw_runs: dict[str, list[dict[str, object]]] = {}

    for conc in concurrencies:
        for rep in range(1, repetitions + 1):
            run_id = f"c{conc}-r{rep}"
            print(
                f"[benchmark] running {run_id}: {requests_per_run} requests, concurrency={conc}...",
                file=progress_stream,
            )
            sampler = VramSampler(gpu_index=gpu_index) if sample_vram else None
            if sampler is not None:
                sampler.start()
            try:
                results, wall_s = execute_batch(
                    base_url=base_url,
                    model=model,
                    prompt=prompt,
                    max_tokens=max_tokens,
                    ignore_eos=ignore_eos,
                    timeout_s=timeout_s,
                    num_requests=requests_per_run,
                    concurrency=conc,
                )
            finally:
                peak_vram = sampler.stop() if sampler is not None else None

            summary = summarize_run(run_id, conc, rep, results, wall_s, peak_vram)
            runs.append(summary)
            raw_runs[run_id] = [asdict(r) for r in results]
            print(
                f"[benchmark] {run_id}: ok={summary['successful']}/{summary['attempted']} "
                f"ttft_p50={summary['ttft_p50_ms']}ms ttft_p95={summary['ttft_p95_ms']}ms "
                f"e2e_p95={summary['e2e_p95_ms']}ms out_tok/s={summary['output_tokens_per_s']} "
                f"prompt_tok={summary['prompt_tokens_mean']} out_tok={summary['completion_tokens_mean']} "
                f"peak_vram={summary['peak_vram_mib']}MiB",
                file=progress_stream,
            )

    return {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "config": {
            "base_url": base_url,
            "model": model,
            "max_tokens": max_tokens,
            "temperature": 0.0,
            "ignore_eos": ignore_eos,
            "warmup": warmup,
            "requests_per_run": requests_per_run,
            "concurrencies": concurrencies,
            "repetitions": repetitions,
            "prompt": prompt,
        },
        "warmup": warmup_summary,
        "runs": runs,
        "raw_runs": raw_runs,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="P2-T02 vLLM streaming benchmark")
    parser.add_argument("--base", default="http://localhost:8000", help="vLLM base URL")
    parser.add_argument("--model", default="Qwen/Qwen2.5-0.5B-Instruct")
    parser.add_argument("--prompt", default=DEFAULT_PROMPT)
    parser.add_argument("--max-tokens", type=int, default=64)
    parser.add_argument(
        "--no-ignore-eos",
        action="store_true",
        help="Allow model to stop before max_tokens (default sets ignore_eos=True)",
    )
    parser.add_argument("--warmup", type=int, default=10)
    parser.add_argument("--requests", type=int, default=100)
    parser.add_argument("--concurrencies", type=int, nargs="+", default=[1, 4])
    parser.add_argument("--repetitions", type=int, default=3)
    parser.add_argument("--timeout", type=float, default=180.0)
    parser.add_argument("--gpu-index", type=int, default=0)
    parser.add_argument("--no-vram", action="store_true", help="Disable nvidia-smi polling")
    parser.add_argument("--output", type=Path, help="Optional JSON output path")
    args = parser.parse_args(argv)

    report = run_benchmark(
        base_url=args.base,
        model=args.model,
        prompt=args.prompt,
        max_tokens=args.max_tokens,
        ignore_eos=not args.no_ignore_eos,
        timeout_s=args.timeout,
        warmup=args.warmup,
        requests_per_run=args.requests,
        concurrencies=args.concurrencies,
        repetitions=args.repetitions,
        sample_vram=not args.no_vram,
        gpu_index=args.gpu_index,
    )

    print()
    print(format_markdown_table(report["runs"]))

    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        print(f"\n[benchmark] saved report to {args.output}", file=sys.stderr)

    any_failed = any(r["failed"] > 0 for r in report["runs"])
    return 1 if any_failed else 0


if __name__ == "__main__":
    sys.exit(main())
