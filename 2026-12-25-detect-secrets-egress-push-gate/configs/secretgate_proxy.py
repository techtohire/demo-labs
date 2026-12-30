#!/usr/bin/env python3
"""Forced DevSecOps Secret-Scanning Push Gate powered by Yelp/detect-secrets 1.5.0."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import json, os, tempfile, time, urllib.request
from detect_secrets.core.secrets_collection import SecretsCollection
from detect_secrets.settings import default_settings

UPSTREAM_GIT = "http://198.51.100.20:8080/v1/commits"
AUDIT_LOG = "/var/log/detect-secrets-audit.jsonl"
STATS = {"accepted": 0, "blocked": 0, "secrets_caught_total": 0}

def scan_payload(filename: str, content: str) -> list[dict]:
    ext = os.path.splitext(filename)[1] or ".conf"
    with tempfile.NamedTemporaryFile("w", suffix=ext, delete=False) as tf:
        tf.write(content)
        tmp_path = tf.name
    try:
        secrets = SecretsCollection()
        with default_settings():
            secrets.scan_file(tmp_path)
        findings = []
        for _, secret_set in secrets.data.items():
            for s in secret_set:
                findings.append({"type": s.type, "line": s.line_number})
        return findings
    finally:
        try:
            os.remove(tmp_path)
        except OSError:
            pass

def log_ev(ev: dict):
    with open(AUDIT_LOG, "a") as f:
        f.write(json.dumps(ev) + "\n")

class SecretGateHandler(BaseHTTPRequestHandler):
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
        if self.path != "/v1/push":
            return self._send(404, {"error": "not_found"})
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length).decode() or "{}")
        fname = body.get("filename", "config.cfg")
        content = body.get("content", "")
        src = self.client_address[0]

        findings = scan_payload(fname, content)
        if findings:
            STATS["blocked"] += 1
            STATS["secrets_caught_total"] += len(findings)
            types = sorted({f["type"] for f in findings})
            log_ev({"ts": int(time.time()), "src": src, "filename": fname, "decision": "BLOCKED", "types": types})
            return self._send(403, {"decision": "BLOCKED", "reason": "SECRET_DETECTED", "secret_types": types, "findings": findings})

        req = urllib.request.Request(
            UPSTREAM_GIT,
            data=json.dumps({"filename": fname, "content": content, "scanned_by": "detect-secrets-1.5.0"}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=10) as r:
            up = json.loads(r.read().decode())
        STATS["accepted"] += 1
        log_ev({"ts": int(time.time()), "src": src, "filename": fname, "decision": "ACCEPTED", "types": []})
        return self._send(200, {"decision": "ACCEPTED", "filename": fname, "upstream": up})

    def log_message(self, *args):
        pass

if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 8080), SecretGateHandler).serve_forever()
