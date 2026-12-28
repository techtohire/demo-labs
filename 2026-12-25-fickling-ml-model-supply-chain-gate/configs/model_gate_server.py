#!/usr/bin/env python3
"""configs/model_gate_server.py — Trail of Bits Fickling Static ML Pickle Admission Gate (:8080)."""
import base64
import hashlib
import json
import os
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from fickling.analysis import Severity, check_safety
from fickling.fickle import Pickled

API_TOKEN = os.environ.get("MODEL_GATE_TOKEN", "FicklingMLGateToken2026")
LEDGER = Path("/var/log/fickling-gate-ledger.jsonl")


class ModelGateHandler(BaseHTTPRequestHandler):
    def _send(self, code: int, obj: dict):
        body = json.dumps(obj, indent=2).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _authed(self) -> bool:
        return self.headers.get("Authorization", "") == f"Bearer {API_TOKEN}"

    def do_GET(self):
        if self.path == "/health":
            self._send(200, {"status": "ok", "scanner": "trailofbits/fickling", "zero_exec_analysis": True})
            return
        if not self._authed():
            self._send(401, {"error": "unauthorized"})
            return
        if self.path == "/ledger":
            rows = [json.loads(l) for l in LEDGER.read_text().splitlines() if l.strip()] if LEDGER.exists() else []
            self._send(200, {"entries": rows, "count": len(rows)})
            return
        self._send(404, {"error": "not_found"})

    def do_POST(self):
        if not self._authed():
            self._send(401, {"error": "unauthorized"})
            return
        if self.path != "/scan-model":
            self._send(404, {"error": "not_found"})
            return
        length = int(self.headers.get("Content-Length", "0"))
        payload = json.loads(self.rfile.read(length).decode())
        model_name = payload.get("model_name", "unknown.pkl")
        raw_bytes = base64.b64decode(payload.get("pickle_b64", ""))
        sha256_hex = hashlib.sha256(raw_bytes).hexdigest()

        # Static bytecode & AST safety analysis — NEVER calls pickle.loads()!
        try:
            pickled = Pickled.load(raw_bytes)
            analysis = check_safety(pickled)
            sev = analysis.severity.name
            findings = str(analysis).strip()[:300]
            approved = (analysis.severity == Severity.LIKELY_SAFE)
        except Exception as exc:
            sev = "PARSE_ERROR"
            findings = str(exc)[:240]
            approved = False

        rec = {
            "ts": int(time.time()),
            "src": self.client_address[0],
            "model_name": model_name,
            "sha256": sha256_hex,
            "severity": sev,
            "decision": "APPROVED" if approved else "DENIED",
            "findings": findings,
        }
        with LEDGER.open("a") as fh:
            fh.write(json.dumps(rec) + "\n")
        self._send(200 if approved else 403, rec)

    def log_message(self, fmt, *args):
        pass


if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 8080), ModelGateHandler).serve_forever()
