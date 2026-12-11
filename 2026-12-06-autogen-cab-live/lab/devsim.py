"""Loopback HTTP simulator for core-sw-1 and core-sw-2 (stdlib only)."""

from __future__ import annotations

import argparse
import json
import os
import signal
import sys
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

# Ensure repo root is on sys.path when executed as `python lab/devsim.py`
REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from lab.devices import SwitchLab  # noqa: E402


class DevSimServer(ThreadingHTTPServer):
    allow_reuse_address = True

    def __init__(self, server_address: tuple[str, int], lab: SwitchLab) -> None:
        self.lab = lab
        super().__init__(server_address, DevSimHandler)


class DevSimHandler(BaseHTTPRequestHandler):
    server: DevSimServer

    def log_message(self, format: str, *args: Any) -> None:
        sys.stdout.write(f"[devsim] {self.command} {self.path} -> {format % args}\n")
        sys.stdout.flush()

    def _send_json(self, status: HTTPStatus, payload: dict[str, Any]) -> None:
        body = json.dumps(payload, indent=2).encode("utf-8")
        self.send_response(int(status))
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self) -> dict[str, Any] | None:
        length_hdr = self.headers.get("Content-Length", "0")
        try:
            length = int(length_hdr)
        except ValueError:
            return None
        if length <= 0:
            return {}
        raw = self.rfile.read(length)
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return None
        return data if isinstance(data, dict) else None

    def do_GET(self) -> None:
        path = urlparse(self.path).path.rstrip("/") or "/"

        if path == "/health":
            self._send_json(
                HTTPStatus.OK,
                {"status": "ok", "switches": self.server.lab.list_switch_names()},
            )
            return

        if path == "/switches":
            self._send_json(HTTPStatus.OK, {"switches": self.server.lab.get_switches()})
            return

        parts = [p for p in path.split("/") if p]
        if len(parts) == 3 and parts[0] == "switches" and parts[2] == "compliance":
            sw_name = parts[1]
            try:
                result = self.server.lab.compliance(sw_name)
            except KeyError as exc:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": str(exc)})
                return
            self._send_json(HTTPStatus.OK, result)
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": f"Not found: {path}"})

    def do_POST(self) -> None:
        path = urlparse(self.path).path.rstrip("/") or "/"

        if path == "/reset":
            self.server.lab.reset()
            self._send_json(
                HTTPStatus.OK,
                {"status": "reset", "switches": self.server.lab.list_switch_names()},
            )
            return

        parts = [p for p in path.split("/") if p]
        if len(parts) == 3 and parts[0] == "switches" and parts[2] == "apply":
            sw_name = parts[1]
            body = self._read_json_body()
            if body is None:
                self._send_json(HTTPStatus.BAD_REQUEST, {"error": "Invalid JSON body"})
                return
            config_text = body.get("config")
            rollback_text = body.get("rollback", "")
            if not isinstance(config_text, str) or not config_text.strip():
                self._send_json(
                    HTTPStatus.BAD_REQUEST,
                    {"error": "Field 'config' must be a non-empty string"},
                )
                return
            if not isinstance(rollback_text, str):
                rollback_text = ""
            try:
                result = self.server.lab.apply_config(sw_name, config_text, rollback_text)
            except KeyError as exc:
                self._send_json(HTTPStatus.NOT_FOUND, {"error": str(exc)})
                return
            self._send_json(HTTPStatus.OK, result)
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": f"Not found: {path}"})


def main() -> int:
    parser = argparse.ArgumentParser(description="Simulated loopback core switch API.")
    parser.add_argument(
        "--port",
        type=int,
        default=int(os.environ.get("DEVSIM_PORT", "18080")),
        help="Loopback port to bind on 127.0.0.1 (default: 18080 or DEVSIM_PORT).",
    )
    parser.add_argument(
        "--pid-file",
        default="devsim.pid",
        help="Path to write server PID file (default: devsim.pid).",
    )
    args = parser.parse_args()

    lab = SwitchLab()
    server = DevSimServer(("127.0.0.1", args.port), lab)

    pid_path = Path(args.pid_file)
    pid_path.write_text(f"{os.getpid()}\n", encoding="utf-8")

    def _handle_signal(signum: int, _frame: Any) -> None:
        raise KeyboardInterrupt(f"Received signal {signum}")

    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)

    sys.stdout.write(
        f"[devsim] listening on http://127.0.0.1:{args.port} (pid={os.getpid()})\n"
    )
    sys.stdout.flush()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        if pid_path.exists():
            try:
                pid_path.unlink()
            except OSError:
                pass
        sys.stdout.write("[devsim] stopped\n")
        sys.stdout.flush()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
