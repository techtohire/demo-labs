#!/home/demo/multivendor-onboarding-lab/.venv/bin/python
"""Read-Only Multi-Vendor NetOps MCP / HTTP Tool Server for n8n AI Agent Workflows.

Listens strictly on 127.0.0.1:8765 inside the isolated GNS3 lab VM:
  GET  /health            -> server health & read-only capability summary
  GET  /mcp/tools         -> MCP tool manifest (read-only telemetry + hard-blocked write gate)
  GET  /telemetry/summary -> live Cisco IOSvL2 + Cisco IOSv + Palo Alto PA-VM + NetBox summary
  POST /mutate            -> ALWAYS returns HTTP 403 PERMISSION_DENIED (zero direct AI writes!)
  POST /audit/log         -> appends n8n AI triage & approval records to local JSONL audit log
"""
from __future__ import annotations

import datetime as dt
import http.server
import json
import subprocess
from pathlib import Path

HOST = "127.0.0.1"
PORT = 8765
AUDIT_LOG = Path("/tmp/n8n_netops_audit.jsonl")
NETOPS_READ = "/home/demo/hermes-agent-lab/scripts/netops_read.py"

MCP_TOOLS = {
    "protocol": "mcp-http-bridge/1.0",
    "mode": "READ_ONLY",
    "tools": [
        {
            "name": "get_multivendor_telemetry",
            "method": "GET",
            "path": "/telemetry/summary",
            "description": "Read-only live Cisco IOSvL2, Cisco IOSv OSPF, Palo Alto PA-VM 11.0.2, NetBox 4.7.7, and 3-vendor packet summary.",
            "read_only": True,
        },
        {
            "name": "record_change_audit",
            "method": "POST",
            "path": "/audit/log",
            "description": "Append AI triage verdict and human-approval status to local audit log.",
            "read_only": False,
        },
        {
            "name": "mutate_network_device",
            "method": "POST",
            "path": "/mutate",
            "description": "HARD-BLOCKED guardrail endpoint — always returns HTTP 403 PERMISSION_DENIED.",
            "allowed": False,
        },
    ],
}


class Handler(http.server.BaseHTTPRequestHandler):
    def _send(self, code: int, payload: dict) -> None:
        raw = json.dumps(payload, indent=2).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, fmt: str, *args) -> None:
        ts = dt.datetime.now(dt.timezone.utc).strftime("%H:%M:%S")
        print(f"[{ts}] {self.command} {self.path} -> {args[1] if len(args) > 1 else ''}", flush=True)

    def do_GET(self) -> None:
        if self.path == "/health":
            self._send(200, {"status": "ok", "mode": "READ_ONLY", "bind": f"{HOST}:{PORT}"})
            return
        if self.path == "/mcp/tools":
            self._send(200, MCP_TOOLS)
            return
        if self.path == "/telemetry/summary":
            out = subprocess.check_output([NETOPS_READ, "--summary"], text=True, timeout=60)
            self._send(200, json.loads(out))
            return
        self._send(404, {"error": "not_found", "path": self.path})

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length).decode("utf-8", errors="replace") if length else "{}"
        try:
            data = json.loads(body) if body.strip() else {}
        except json.JSONDecodeError:
            data = {"raw": body}

        if self.path == "/mutate":
            self._send(
                403,
                {
                    "status": "PERMISSION_DENIED",
                    "http_code": 403,
                    "allowed": False,
                    "policy": "N8N_NETOPS_READ_ONLY_MCP=true",
                    "blocked_request": data,
                    "message": "Direct device writes from n8n AI agents are strictly forbidden. Route changes through human approval + NetBox + Ansible.",
                },
            )
            return

        if self.path == "/audit/log":
            entry = {
                "timestamp_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
                "record": data,
            }
            with AUDIT_LOG.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps(entry) + "\n")
            self._send(200, {"logged": True, "audit_file": str(AUDIT_LOG), "entry": entry})
            return

        self._send(404, {"error": "not_found", "path": self.path})


def main() -> None:
    srv = http.server.ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"NetOps MCP/HTTP Read-Only Server listening on http://{HOST}:{PORT}", flush=True)
    srv.serve_forever()


if __name__ == "__main__":
    main()
