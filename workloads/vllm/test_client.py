#!/usr/bin/env python3
"""CPU-only unit tests for workloads/vllm/client.py (P2-T01).

Exercises SSE stream parsing, request payload fields, and empty-response error
handling against an in-process mock HTTP server. Does not validate GPU or vLLM
server behavior.
"""

from __future__ import annotations

import contextlib
import http.server
import io
import json
import sys
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import client  # noqa: E402


class _MockSSEHandler(http.server.BaseHTTPRequestHandler):
    sse_lines: list[str] = []
    recorded_path: str = ""
    recorded_payload: dict = {}

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        return

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length).decode("utf-8")
        type(self).recorded_path = self.path
        type(self).recorded_payload = json.loads(body)

        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.end_headers()
        for line in self.sse_lines:
            self.wfile.write(f"{line}\n".encode("utf-8"))
        self.wfile.flush()


@contextlib.contextmanager
def _mock_server(sse_lines: list[str]):
    class Handler(_MockSSEHandler):
        pass

    Handler.sse_lines = sse_lines
    Handler.recorded_path = ""
    Handler.recorded_payload = {}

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


class ClientStreamTests(unittest.TestCase):
    def test_streams_tokens_and_ignores_non_content_events(self) -> None:
        events = [
            ": keep-alive",
            "",
            'data: {"choices": [{"delta": {"role": "assistant"}}]}',
            'data: {"choices": [{"delta": {"content": "A GPU "}}]}',
            'data: {"choices": [{"delta": {}}]}',
            'data: {"choices": [{"delta": {"content": "accelerates math."}}]}',
            "data: [DONE]",
        ]
        stdout = io.StringIO()
        stderr = io.StringIO()

        with _mock_server(events) as (base, handler):
            with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
                client.stream_completion(base, "Qwen/Qwen2.5-0.5B-Instruct")

        self.assertEqual(stdout.getvalue(), "A GPU accelerates math.\n")
        self.assertEqual(handler.recorded_path, "/v1/chat/completions")
        self.assertEqual(handler.recorded_payload["model"], "Qwen/Qwen2.5-0.5B-Instruct")
        self.assertTrue(handler.recorded_payload["stream"])
        self.assertEqual(handler.recorded_payload["temperature"], 0.0)
        self.assertEqual(handler.recorded_payload["max_tokens"], 64)
        self.assertIn("tokens=2", stderr.getvalue())

    def test_empty_stream_raises_system_exit(self) -> None:
        events = ["data: [DONE]"]
        stderr = io.StringIO()

        with _mock_server(events) as (base, _):
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(stderr):
                with self.assertRaises(SystemExit) as ctx:
                    client.stream_completion(base, "Qwen/Qwen2.5-0.5B-Instruct")

        self.assertIn("FAIL: no completion tokens received", str(ctx.exception))

    def test_role_only_chunks_without_content_raise_system_exit(self) -> None:
        events = [
            'data: {"choices": [{"delta": {"role": "assistant"}}]}',
            'data: {"choices": [{"delta": {}}]}',
            "data: [DONE]",
        ]

        with _mock_server(events) as (base, _):
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as ctx:
                    client.stream_completion(base, "Qwen/Qwen2.5-0.5B-Instruct")

        self.assertIn("FAIL: no completion tokens received", str(ctx.exception))

    def test_truncated_stream_without_done_raises_system_exit(self) -> None:
        events = [
            'data: {"choices": [{"delta": {"content": "Partial answer"}}]}',
        ]

        with _mock_server(events) as (base, _):
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                with self.assertRaises(SystemExit) as ctx:
                    client.stream_completion(base, "Qwen/Qwen2.5-0.5B-Instruct")

        self.assertIn("FAIL: stream ended before [DONE]", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
