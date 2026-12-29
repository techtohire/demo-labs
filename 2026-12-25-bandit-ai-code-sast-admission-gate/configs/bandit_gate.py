#!/usr/bin/env python3
"""Forced AI-Generated Python Code SAST Admission Gate powered by PyCQA/bandit 1.9.4."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import json, os, subprocess, tempfile, time, urllib.request

UPSTREAM_RUNNER = "http://198.51.100.20:8080/v1/deploy"
AUDIT_LOG = "/var/log/bandit-sast-audit.jsonl"
STATS = {"approved": 0, "blocked": 0, "findings_total": 0}

def run_bandit(code: str) -> list[dict]:
    with tempfile.NamedTemporaryFile("w", suffix=".py", delete=False) as tf:
        tf.write(code)
        path = tf.name
    try:
        proc = subprocess.run(["bandit", "-f", "json", "-q", path], capture_output=True, text=True)
        raw = proc.stdout[proc.stdout.find("{"):] if "{" in proc.stdout else "{}"
        data = json.loads(raw)
        return [
            {
                "test_id": r["test_id"],
                "severity": r["issue_severity"],
                "confidence": r["issue_confidence"],
                "text": r["issue_text"],
                "line": r["line_number"],
            }
            for r in data.get("results", [])
            if r.get("issue_severity") in ("MEDIUM", "HIGH")
        ]
    finally:
        try:
            os.remove(path)
        except OSError:
            pass

def log_ev(ev: dict):
    with open(AUDIT_LOG, "a") as f:
        f.write(json.dumps(ev) + "\n")

class BanditGateHandler(BaseHTTPRequestHandler):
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
        fname = body.get("filename", "agent_script.py")
        code = body.get("code", "")
        src = self.client_address[0]

        issues = run_bandit(code)
        if issues:
            STATS["blocked"] += 1
            STATS["findings_total"] += len(issues)
            ids = sorted({i["test_id"] for i in issues})
            log_ev({"ts": int(time.time()), "src": src, "filename": fname, "decision": "BLOCKED", "test_ids": ids})
            return self._send(403, {"decision": "BLOCKED", "reason": "SAST_POLICY_BLOCKED", "test_ids": ids, "issues": issues})

        req = urllib.request.Request(
            UPSTREAM_RUNNER,
            data=json.dumps({"filename": fname, "code": code, "sast_engine": "bandit-1.9.4"}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=10) as r:
            up = json.loads(r.read().decode())
        STATS["approved"] += 1
        log_ev({"ts": int(time.time()), "src": src, "filename": fname, "decision": "APPROVED", "test_ids": []})
        return self._send(200, {"decision": "APPROVED", "filename": fname, "upstream": up})

    def log_message(self, *args):
        pass

if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 8080), BanditGateHandler).serve_forever()
