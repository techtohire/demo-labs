#!/usr/bin/env python3
"""configs/release_gate_server.py — Authenticated CycloneDX SBOM Policy Admission Gate (:8080)."""
import hashlib
import json
import os
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

PORT = int(os.environ.get("GATE_PORT", "8080"))
API_TOKEN = os.environ.get("GATE_API_TOKEN", "syft-lab-gate-token-77")
POLICY_PATH = Path(os.environ.get("GATE_POLICY_PATH", "/etc/sbom-gate/policy.json"))
LEDGER_PATH = Path(os.environ.get("GATE_LEDGER_PATH", "/var/log/sbom-gate-ledger.jsonl"))


def ver_tuple(v: str) -> tuple[int, ...]:
    parts = []
    for tok in str(v).split("."):
        digits = "".join(ch for ch in tok if ch.isdigit())
        parts.append(int(digits) if digits else 0)
    return tuple(parts or [0])


def evaluate_sbom(sbom: dict, policy: dict) -> list[dict]:
    violations = []
    if sbom.get("bomFormat") != policy.get("required_bom_format", "CycloneDX"):
        violations.append({"rule": "bomFormat", "detail": f"Expected CycloneDX, got {sbom.get('bomFormat')}"})
    components = sbom.get("components", [])
    if len(components) < policy.get("min_components", 1):
        violations.append({"rule": "min_components", "detail": f"Only {len(components)} components found"})
    blocked = policy.get("blocked_packages", [])
    for comp in components:
        cname = str(comp.get("name", "")).lower()
        cver = str(comp.get("version", "0"))
        for rule in blocked:
            if cname == rule["name"].lower() and ver_tuple(cver) <= ver_tuple(rule["max_blocked_version"]):
                violations.append({
                    "rule": "blocked_package",
                    "package": comp.get("name"),
                    "version": cver,
                    "reason": rule["reason"],
                })
    return violations


class GateHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _send(self, code: int, payload: dict):
        body = json.dumps(payload, indent=2).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _check_auth(self) -> bool:
        return self.headers.get("Authorization", "") == f"Bearer {API_TOKEN}"

    def do_GET(self):
        if self.path == "/health":
            self._send(200, {"status": "ok", "service": "sbom-release-gate"})
            return
        if not self._check_auth():
            self._send(401, {"error": "unauthorized", "detail": "Missing or invalid Bearer token"})
            return
        if self.path == "/api/v1/sbom/ledger":
            entries = []
            if LEDGER_PATH.exists():
                for line in LEDGER_PATH.read_text().splitlines():
                    if line.strip():
                        entries.append(json.loads(line))
            self._send(200, {"count": len(entries), "entries": entries})
            return
        self._send(404, {"error": "not_found"})

    def do_POST(self):
        if not self._check_auth():
            self._send(401, {"error": "unauthorized", "detail": "Missing or invalid Bearer token"})
            return
        if self.path != "/api/v1/sbom/evaluate":
            self._send(404, {"error": "not_found"})
            return
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length)
        try:
            sbom = json.loads(raw.decode())
        except Exception as exc:
            self._send(400, {"error": "invalid_json", "detail": str(exc)})
            return
        policy = json.loads(POLICY_PATH.read_text())
        violations = evaluate_sbom(sbom, policy)
        sbom_sha256 = hashlib.sha256(raw).hexdigest()
        release_name = self.headers.get("X-Release-Name", "unknown-release")
        decision = "APPROVED" if not violations else "DENIED"
        record = {
            "timestamp": int(time.time()),
            "client_ip": self.client_address[0],
            "release": release_name,
            "bom_format": sbom.get("bomFormat"),
            "spec_version": sbom.get("specVersion"),
            "component_count": len(sbom.get("components", [])),
            "sbom_sha256": sbom_sha256,
            "decision": decision,
            "violations": violations,
        }
        LEDGER_PATH.parent.mkdir(parents=True, exist_ok=True)
        with LEDGER_PATH.open("a") as fh:
            fh.write(json.dumps(record) + "\n")
        self._send(200 if decision == "APPROVED" else 403, record)


if __name__ == "__main__":
    HTTPServer(("0.0.0.0", PORT), GateHandler).serve_forever()
