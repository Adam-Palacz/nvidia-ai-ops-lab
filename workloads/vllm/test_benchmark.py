#!/usr/bin/env python3
"""CPU-only unit tests for workloads/vllm/benchmark.py (P2-T02).

Validates percentile math, TTFT/E2E timing, server usage parsing, warmup
exclusion, output tokens/s calculation, concurrency overlap, and error counting
against an in-process mock SSE server. Does not validate GPU or vLLM behavior.
"""

from __future__ import annotations

import contextlib
import http.server
import io
import json
from pathlib import Path
import sys
import threading
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import benchmark  # noqa: E402


class _MockBenchmarkHandler(http.server.BaseHTTPRequestHandler):
    lock = threading.Lock()
    request_counter = 0
    recorded_payloads: list[dict] = []
    delay_before_first_s = 0.0
    delay_before_done_s = 0.0
    fail_on_indices: set[int] = set()
    truncate_on_indices: set[int] = set()
    barrier: threading.Barrier | None = None
    prompt_tokens = 128
    completion_tokens = 64

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        return

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        payload = json.loads(self.rfile.read(length).decode("utf-8"))
        with type(self).lock:
            idx = type(self).request_counter
            type(self).request_counter += 1
            type(self).recorded_payloads.append(payload)

        if type(self).barrier is not None:
            type(self).barrier.wait()

        if idx in type(self).fail_on_indices:
            self.send_response(500)
            self.end_headers()
            self.wfile.write(b"internal error")
            return

        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()

        if type(self).delay_before_first_s > 0:
            time.sleep(type(self).delay_before_first_s)

        events = [
            'data: {"choices": [{"delta": {"role": "assistant"}}]}',
            'data: {"choices": [{"delta": {"content": "hello "}}]}',
        ]
        for line in events:
            self.wfile.write(f"{line}\n".encode("utf-8"))
            self.wfile.flush()

        if type(self).delay_before_done_s > 0:
            time.sleep(type(self).delay_before_done_s)

        if idx in type(self).truncate_on_indices:
            return

        self.wfile.write(b'data: {"choices": [{"delta": {"content": "world"}}]}\n')
        usage_event = json.dumps(
            {
                "choices": [],
                "usage": {
                    "prompt_tokens": type(self).prompt_tokens,
                    "completion_tokens": type(self).completion_tokens,
                },
            }
        )
        self.wfile.write(f"data: {usage_event}\n".encode("utf-8"))
        self.wfile.write(b"data: [DONE]\n")
        self.wfile.flush()


@contextlib.contextmanager
def _mock_server(
    *,
    delay_before_first_s: float = 0.0,
    delay_before_done_s: float = 0.0,
    fail_on_indices: set[int] | None = None,
    truncate_on_indices: set[int] | None = None,
    barrier: threading.Barrier | None = None,
):
    class Handler(_MockBenchmarkHandler):
        pass

    Handler.lock = threading.Lock()
    Handler.request_counter = 0
    Handler.recorded_payloads = []
    Handler.delay_before_first_s = delay_before_first_s
    Handler.delay_before_done_s = delay_before_done_s
    Handler.fail_on_indices = set(fail_on_indices or set())
    Handler.truncate_on_indices = set(truncate_on_indices or set())
    Handler.barrier = barrier

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{port}", Handler
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=2)


class BenchmarkTests(unittest.TestCase):
    def test_percentile_interpolation(self) -> None:
        self.assertIsNone(benchmark.percentile([], 50.0))
        self.assertEqual(benchmark.percentile([42.0], 95.0), 42.0)
        self.assertAlmostEqual(benchmark.percentile([10.0, 20.0, 30.0, 40.0], 50.0), 25.0)
        self.assertAlmostEqual(benchmark.percentile([0.0, 100.0], 95.0), 95.0)

    def test_warmup_excluded_and_usage_recorded(self) -> None:
        with _mock_server(delay_before_first_s=0.01, delay_before_done_s=0.01) as (base, handler):
            report = benchmark.run_benchmark(
                base_url=base,
                model="Qwen/Qwen2.5-0.5B-Instruct",
                prompt="test prompt",
                max_tokens=64,
                ignore_eos=True,
                timeout_s=10.0,
                warmup=2,
                requests_per_run=4,
                concurrencies=[1],
                repetitions=2,
                sample_vram=False,
                progress_stream=io.StringIO(),
            )

        # 2 warmup + (2 repetitions * 4 measured) = 10 total HTTP requests
        self.assertEqual(handler.request_counter, 10)
        self.assertEqual(report["warmup"]["successful"], 2)
        self.assertEqual(len(report["runs"]), 2)

        for run in report["runs"]:
            raw = report["raw_runs"][run["run_id"]]
            exact_wall = max(r["end_ts"] for r in raw) - min(r["start_ts"] for r in raw)
            self.assertEqual(run["attempted"], 4)
            self.assertEqual(run["successful"], 4)
            self.assertEqual(run["failed"], 0)
            self.assertEqual(run["total_output_tokens"], 256)
            self.assertEqual(run["prompt_tokens_mean"], 128.0)
            self.assertEqual(run["completion_tokens_mean"], 64.0)
            self.assertGreater(run["ttft_p50_ms"], 5.0)
            self.assertGreater(run["e2e_p95_ms"], run["ttft_p50_ms"])
            self.assertAlmostEqual(
                run["output_tokens_per_s"],
                round(256 / exact_wall, 2),
                places=2,
            )

        first_payload = handler.recorded_payloads[0]
        self.assertTrue(first_payload["stream"])
        self.assertEqual(first_payload["stream_options"], {"include_usage": True})
        self.assertEqual(first_payload["temperature"], 0.0)
        self.assertTrue(first_payload["ignore_eos"])

    def test_failures_and_truncated_streams_reported_separately(self) -> None:
        # Index 0 = warmup (ok), measured indices 1..4: 1=HTTP 500, 2=truncated, 3..4=ok
        with _mock_server(fail_on_indices={1}, truncate_on_indices={2}) as (base, _):
            report = benchmark.run_benchmark(
                base_url=base,
                model="Qwen/Qwen2.5-0.5B-Instruct",
                prompt="test prompt",
                max_tokens=64,
                ignore_eos=True,
                timeout_s=10.0,
                warmup=1,
                requests_per_run=4,
                concurrencies=[1],
                repetitions=1,
                sample_vram=False,
                progress_stream=io.StringIO(),
            )

        run = report["runs"][0]
        self.assertEqual(run["attempted"], 4)
        self.assertEqual(run["successful"], 2)
        self.assertEqual(run["failed"], 2)
        self.assertEqual(run["total_output_tokens"], 128)
        self.assertTrue(any("HTTPError 500" in e for e in run["errors"]))
        self.assertTrue(any("before [DONE]" in e for e in run["errors"]))

    def test_concurrency_overlaps_requests(self) -> None:
        # A 4-party barrier only releases if all 4 requests are simultaneously in flight.
        barrier = threading.Barrier(4, timeout=5.0)
        with _mock_server(barrier=barrier) as (base, _):
            report = benchmark.run_benchmark(
                base_url=base,
                model="Qwen/Qwen2.5-0.5B-Instruct",
                prompt="test prompt",
                max_tokens=64,
                ignore_eos=True,
                timeout_s=10.0,
                warmup=0,
                requests_per_run=4,
                concurrencies=[4],
                repetitions=1,
                sample_vram=False,
                progress_stream=io.StringIO(),
            )

        run = report["runs"][0]
        self.assertEqual(run["successful"], 4)
        self.assertEqual(run["failed"], 0)

    def test_markdown_table_contains_expected_columns(self) -> None:
        table = benchmark.format_markdown_table(
            [
                {
                    "run_id": "c1-r1",
                    "concurrency": 1,
                    "successful": 100,
                    "attempted": 100,
                    "ttft_p50_ms": 12.34,
                    "ttft_p95_ms": 18.9,
                    "e2e_p95_ms": 420.5,
                    "output_tokens_per_s": 150.25,
                    "peak_vram_mib": 6521,
                }
            ]
        )
        self.assertIn("| c1-r1 | 1 | 100 / 100 | 12.34 / 18.90 | 420.50 | 150.25 | 6521 |", table)


if __name__ == "__main__":
    unittest.main()
