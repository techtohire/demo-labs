#!/usr/bin/env python3
"""Local HTTP proxy for Ollama on 127.0.0.1:11435 -> 127.0.0.1:11434.

Injects `"reasoning_effort": "none"` on `/v1/chat/completions` so qwen3:8b
skips slow CPU reasoning tokens, and logs every model call to JSONL.
"""

from __future__ import annotations

import datetime as dt
import http.server
import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request

BIND_HOST = "127.0.0.1"
BIND_PORT = int(os.environ.get("OLLAMA_PROXY_PORT", "11435"))
UPSTREAM = os.environ.get("OLLAMA_UPSTREAM", "http://127.0.0.1:11434").rstrip("/")
OUT_DIR = os.environ.get("OUT_DIR", ".")
TIMING_LOG = os.environ.get(
    "MODEL_TIMINGS_LOG", os.path.join(OUT_DIR, "model_timings.jsonl")
)
UPSTREAM_TIMEOUT = int(os.environ.get("OLLAMA_UPSTREAM_TIMEOUT", "600"))

_log_lock = threading.Lock()


def _append_log(record: dict) -> None:
    os.makedirs(os.path.dirname(os.path.abspath(TIMING_LOG)), exist_ok=True)
    line = json.dumps(record, ensure_ascii=True)
    with _log_lock:
        with open(TIMING_LOG, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")


class OllamaProxyHandler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt: str, *args) -> None:
        return

    def do_GET(self) -> None:
        if self.path == "/health":
            payload = json.dumps({"status": "ok", "upstream": UPSTREAM}).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return
        self._forward("GET")

    def do_POST(self) -> None:
        self._forward("POST")

    def _forward(self, method: str) -> None:
        length = int(self.headers.get("Content-Length", "0") or "0")
        raw_body = self.rfile.read(length) if length > 0 else b""

        model_name = None
        is_chat = self.path.split("?", 1)[0] == "/v1/chat/completions"
        if method == "POST" and raw_body:
            try:
                parsed = json.loads(raw_body.decode("utf-8"))
                if isinstance(parsed, dict):
                    model_name = parsed.get("model")
                    if is_chat:
                        parsed["reasoning_effort"] = "none"
                        raw_body = json.dumps(parsed).encode("utf-8")
            except (UnicodeDecodeError, json.JSONDecodeError):
                pass

        headers = {}
        for key in ("Content-Type", "Accept", "Authorization"):
            val = self.headers.get(key)
            if val:
                headers[key] = val
        if method == "POST" and "Content-Type" not in headers:
            headers["Content-Type"] = "application/json"

        req = urllib.request.Request(
            url=f"{UPSTREAM}{self.path}",
            data=raw_body if method == "POST" else None,
            headers=headers,
            method=method,
        )

        started = time.monotonic()
        ts = dt.datetime.now(dt.timezone.utc).isoformat()
        status = 502
        resp_body = b""
        resp_ctype = "application/json"

        try:
            with urllib.request.urlopen(req, timeout=UPSTREAM_TIMEOUT) as resp:
                status = resp.status
                resp_body = resp.read()
                resp_ctype = resp.headers.get("Content-Type", "application/json")
        except urllib.error.HTTPError as exc:
            status = exc.code
            resp_body = exc.read()
            resp_ctype = exc.headers.get("Content-Type", "application/json")
        except Exception as exc:
            resp_body = json.dumps({"error": str(exc)}).encode("utf-8")

        elapsed_s = round(time.monotonic() - started, 3)

        prompt_tokens = None
        completion_tokens = None
        finish_reason = None
        if is_chat and resp_body:
            try:
                data = json.loads(resp_body.decode("utf-8"))
                usage = data.get("usage") or {}
                prompt_tokens = usage.get("prompt_tokens")
                completion_tokens = usage.get("completion_tokens")
                choices = data.get("choices") or []
                if choices:
                    finish_reason = choices[0].get("finish_reason")
            except (UnicodeDecodeError, json.JSONDecodeError):
                pass

        if is_chat:
            _append_log(
                {
                    "timestamp": ts,
                    "path": self.path,
                    "model": model_name,
                    "elapsed_s": elapsed_s,
                    "status": status,
                    "prompt_tokens": prompt_tokens,
                    "completion_tokens": completion_tokens,
                    "finish_reason": finish_reason,
                }
            )

        self.send_response(status)
        self.send_header("Content-Type", resp_ctype)
        self.send_header("Content-Length", str(len(resp_body)))
        self.end_headers()
        self.wfile.write(resp_body)


def main() -> None:
    server = http.server.ThreadingHTTPServer((BIND_HOST, BIND_PORT), OllamaProxyHandler)
    print(
        f"ollama_proxy listening on http://{BIND_HOST}:{BIND_PORT} -> {UPSTREAM} "
        f"(log: {TIMING_LOG})",
        flush=True,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
