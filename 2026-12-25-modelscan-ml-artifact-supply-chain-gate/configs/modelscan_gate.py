#!/usr/bin/env python3
"""Air-gapped ProtectAI ModelScan v0.8.8 ML Model Supply-Chain Admission Gate."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import base64, json, os, tempfile, time, urllib.request
from modelscan.modelscan import ModelScan

UPSTREAM_REG = "http://198.51.100.20:8080/v1/register"
AUDIT_LOG = "/var/log/modelscan-gate-audit.jsonl"
STATS = {"approved": 0, "blocked": 0, "unsafe_ops_total": 0}

def scan_artifact(filename: str, raw_bytes: bytes) -> list[dict]:
    suffix = os.path.splitext(filename)[1] or ".pkl"
    with tempfile.NamedTemporaryFile("wb", suffix=suffix, delete=False) as tf:
        tf.write(raw_bytes)
        mpath = tf.name
    try:
        scanner = ModelScan()
        res = scanner.scan(mpath)
        issues = []
        for iss in res.get("issues", []):
            det = getattr(iss, "details", None)
            if det is not None:
                issues.append({
                    "severity": str(getattr(iss, "severity", "CRITICAL")),
                    "module": getattr(det, "module", ""),
                    "operator": getattr(det, "operator", ""),
                    "description": str(iss.print() if hasattr(iss, "print") else det),
                })
            elif isinstance(iss, dict):
                issues.append(iss)
            else:
                issues.append({"severity": "CRITICAL", "operator": str(iss)})
        return issues
    finally:
        try:
            os.remove(mpath)
        except OSError:
            pass

def log_ev(ev: dict):
    with open(AUDIT_LOG, "a") as f:
        f.write(json.dumps(ev) + "\n")

class ModelScanHandler(BaseHTTPRequestHandler):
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
        if self.path != "/v1/upload":
            return self._send(404, {"error": "not_found"})
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length).decode() or "{}")
        name = body.get("name", "model.pkl")
        b64 = body.get("artifact_b64", "")
        raw = base64.b64decode(b64)
        src = self.client_address[0]

        issues = scan_artifact(name, raw)
        if issues:
            STATS["blocked"] += 1
            STATS["unsafe_ops_total"] += len(issues)
            ops = [f"{i.get('module','')}.{i.get('operator','')}".strip(".") for i in issues]
            log_ev({"ts": int(time.time()), "src": src, "name": name, "decision": "BLOCKED", "operators": ops})
            return self._send(403, {"decision": "BLOCKED", "reason": "MODELSCAN_UNSAFE_OPERATOR", "operators": ops, "issues": issues})

        req = urllib.request.Request(
            UPSTREAM_REG,
            data=json.dumps({"name": name, "artifact_b64": b64, "scanner": "modelscan-0.8.8"}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=10) as r:
            up = json.loads(r.read().decode())
        STATS["approved"] += 1
        log_ev({"ts": int(time.time()), "src": src, "name": name, "decision": "APPROVED", "operators": []})
        return self._send(200, {"decision": "APPROVED", "name": name, "upstream": up})

    def log_message(self, *args):
        pass

if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 8080), ModelScanHandler).serve_forever()
