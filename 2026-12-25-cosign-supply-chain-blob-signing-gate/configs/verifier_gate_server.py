#!/usr/bin/env python3
"""configs/verifier_gate_server.py — Air-Gapped Sigstore Cosign v3.1.7 Public-Key Admission Gate (:8080)."""
import base64
import hashlib
import json
import os
import subprocess
import tempfile
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

API_TOKEN = os.environ.get("COSIGN_GATE_TOKEN", "CosignGateLabToken2026")
PUB_KEY = Path("/etc/cosign/cosign.pub")
LEDGER = Path("/var/log/cosign-gate-ledger.jsonl")


class GateHandler(BaseHTTPRequestHandler):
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
            self._send(200, {"status": "ok", "pubkey_loaded": PUB_KEY.exists(), "has_private_key": Path("/etc/cosign/cosign.key").exists()})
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
        if self.path != "/verify-release":
            self._send(404, {"error": "not_found"})
            return
        length = int(self.headers.get("Content-Length", "0"))
        payload = json.loads(self.rfile.read(length).decode())
        release = payload.get("release", "unknown")
        artifact_b64 = payload.get("artifact_b64", "")
        bundle_json = payload.get("bundle")
        if not artifact_b64 or not bundle_json:
            rec = {"ts": int(time.time()), "src": self.client_address[0], "release": release, "decision": "DENIED", "reason": "missing_artifact_or_bundle"}
            with LEDGER.open("a") as fh:
                fh.write(json.dumps(rec) + "\n")
            self._send(403, rec)
            return

        artifact_bytes = base64.b64decode(artifact_b64)
        sha256_hex = hashlib.sha256(artifact_bytes).hexdigest()
        with tempfile.TemporaryDirectory() as td:
            art_p = Path(td) / "artifact.bin"
            bun_p = Path(td) / "artifact.bundle.json"
            art_p.write_bytes(artifact_bytes)
            bun_p.write_text(json.dumps(bundle_json))
            res = subprocess.run(
                [
                    "cosign", "verify-blob",
                    "--rekor-threshold=0",
                    "--key", str(PUB_KEY),
                    "--bundle", str(bun_p),
                    str(art_p),
                ],
                capture_output=True,
                text=True,
            )
        verified = res.returncode == 0
        decision = "APPROVED" if verified else "DENIED"
        rec = {
            "ts": int(time.time()),
            "src": self.client_address[0],
            "release": release,
            "sha256": sha256_hex,
            "decision": decision,
            "cosign_rc": res.returncode,
            "detail": (res.stdout + " " + res.stderr).strip()[:180],
        }
        with LEDGER.open("a") as fh:
            fh.write(json.dumps(rec) + "\n")
        self._send(200 if verified else 403, rec)

    def log_message(self, fmt, *args):
        pass


if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 8080), GateHandler).serve_forever()
