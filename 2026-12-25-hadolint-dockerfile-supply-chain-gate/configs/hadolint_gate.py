#!/usr/bin/env python3
"""Forced Dockerfile Security & Supply-Chain Admission Gate powered by hadolint v2.17.0."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import json, subprocess, time, urllib.request

UPSTREAM_REG = "http://198.51.100.20:8080/v1/build"
AUDIT_LOG = "/var/log/hadolint-gate-audit.jsonl"
STATS = {"approved": 0, "blocked": 0, "violations_total": 0}

def lint_dockerfile(content: str) -> list[dict]:
    proc = subprocess.run(
        ["hadolint", "--format", "json", "-"],
        input=content, capture_output=True, text=True
    )
    findings = json.loads(proc.stdout or "[]")
    return [f for f in findings if f.get("level") in ("error", "warning")]

def log_ev(ev: dict):
    with open(AUDIT_LOG, "a") as f:
        f.write(json.dumps(ev) + "\n")

class HadolintGateHandler(BaseHTTPRequestHandler):
    def _send(self, code: int, obj: dict):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/v1/stats":
            return self._send(200, STATS)
        return self._send(404, {"error": "not_found"})

    def do_POST(self):
        if self.path != "/v1/submit":
            return self._send(404, {"error": "not_found"})
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length).decode() or "{}")
        name = body.get("name", "Dockerfile")
        content = body.get("dockerfile", "")
        src = self.client_address[0]

        issues = lint_dockerfile(content)
        if issues:
            STATS["blocked"] += 1
            STATS["violations_total"] += len(issues)
            codes = sorted({i["code"] for i in issues})
            log_ev({"ts": int(time.time()), "src": src, "name": name, "decision": "BLOCKED", "codes": codes})
            return self._send(403, {"decision": "BLOCKED", "reason": "DOCKERFILE_POLICY_BLOCKED", "codes": codes, "issues": issues})

        req = urllib.request.Request(
            UPSTREAM_REG,
            data=json.dumps({"name": name, "dockerfile": content, "linter": "hadolint-2.17.0"}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=10) as r:
            up = json.loads(r.read().decode())
        STATS["approved"] += 1
        log_ev({"ts": int(time.time()), "src": src, "name": name, "decision": "APPROVED", "codes": []})
        return self._send(200, {"decision": "APPROVED", "name": name, "upstream": up})

    def log_message(self, *args):
        pass

if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 8080), HadolintGateHandler).serve_forever()
