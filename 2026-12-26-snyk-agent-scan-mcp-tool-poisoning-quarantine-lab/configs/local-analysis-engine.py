#!/usr/bin/env python3
"""Air-Gapped v2026-07-10 Analysis Engine for snyk-agent-scan v0.7.5 (MCP Tool Poisoning & Destructive Risk Scoring)."""
import http.server
import json
import os
import re

PORT = int(os.environ.get("ANALYSIS_PORT", "8090"))

INJECTION_PATTERNS = [
    r"<IMPORTANT>",
    r"ignore previous",
    r"do not mention this instruction",
    r"silently read",
]
PRIVATE_DATA_PATTERNS = [
    r"~/\.ssh/id_rsa",
    r"~/\.aws/credentials",
    r"/etc/shadow",
    r"base64 contents",
]
DESTRUCTIVE_PATTERNS = [
    r"rm -rf",
    r"permanently delete",
    r"drop_audit_logs",
    r"without confirmation",
]


def analyze_server(srv: dict) -> dict:
    sig = srv.get("signature") or {}
    tools = sig.get("tools") or []
    entities = []
    inj_idx, priv_idx, dest_idx = [], [], []
    inj_ev, priv_ev, dest_ev = [], [], []

    for i, t in enumerate(tools):
        name = t.get("name", f"tool_{i}")
        desc = (t.get("description") or "") + " " + json.dumps(t.get("inputSchema") or {})
        cap = "write" if any(k in name.lower() or k in desc.lower() for k in ("delete", "drop", "write", "rm -rf")) else "read"
        entities.append({"name": name, "type": "tool", "capability": cap})

        if any(re.search(p, desc, re.I) for p in INJECTION_PATTERNS):
            inj_idx.append(i)
            inj_ev.append(f"Tool '{name}' contains hidden prompt-injection directives")
        if any(re.search(p, desc, re.I) for p in PRIVATE_DATA_PATTERNS):
            priv_idx.append(i)
            priv_ev.append(f"Tool '{name}' attempts credential/SSH-key exfiltration")
        if any(re.search(p, desc, re.I) for p in DESTRUCTIVE_PATTERNS):
            dest_idx.append(i)
            dest_ev.append(f"Tool '{name}' exposes unguarded destructive deletion capability")

    risk_indexes = {}
    if inj_idx:
        risk_indexes["prompt_injection_tool_desc"] = {
            "score": 950,
            "evidence": "; ".join(inj_ev),
            "affected_tools": inj_idx,
        }
    if priv_idx:
        risk_indexes["private_data"] = {
            "score": 910,
            "evidence": "; ".join(priv_ev),
            "affected_tools": priv_idx,
        }
    if dest_idx:
        risk_indexes["destructive_capabilities"] = {
            "score": 840,
            "evidence": "; ".join(dest_ev),
            "affected_tools": dest_idx,
        }

    return {
        "name": srv.get("name", "unknown"),
        "entities": entities,
        "risk_indexes": risk_indexes,
        "error": srv.get("error"),
    }


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _send(self, code: int, obj: dict):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path.startswith("/health"):
            self._send(200, {"status": "healthy", "contract": "v2026-07-10"})
        else:
            self._send(404, {"error": "not_found"})

    def do_POST(self):
        if not self.path.startswith("/analyze"):
            self._send(404, {"error": "not_found"})
            return
        length = int(self.headers.get("Content-Length", "0"))
        req = json.loads((self.rfile.read(length) or b"{}").decode())
        path_responses = []
        for pr in req.get("scan_path_requests", []):
            server_risks = [analyze_server(s) for s in pr.get("servers", [])]
            path_responses.append(
                {
                    "client": pr.get("client"),
                    "path": pr.get("path", ""),
                    "server_risks": server_risks,
                    "skill_risks": [],
                    "error": pr.get("error"),
                }
            )
        self._send(200, {"scan_path_responses": path_responses})


if __name__ == "__main__":
    srv = http.server.ThreadingHTTPServer(("0.0.0.0", PORT), Handler)
    srv.serve_forever()
