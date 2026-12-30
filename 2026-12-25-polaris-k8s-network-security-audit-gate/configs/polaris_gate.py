#!/usr/bin/env python3
"""Air-gapped Fairwinds Polaris v10.2.9 K8s Network & Security Audit Gate."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import json, os, subprocess, tempfile, time, urllib.request

UPSTREAM_K8S = "http://198.51.100.20:8080/v1/apply"
AUDIT_LOG = "/var/log/polaris-gate-audit.jsonl"
STATS = {"approved": 0, "blocked": 0, "danger_checks_total": 0}

def audit_manifest(yaml_text: str) -> list[dict]:
    with tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False) as tf:
        tf.write(yaml_text)
        mpath = tf.name
    try:
        proc = subprocess.run(
            ["polaris", "audit", "--audit-path", mpath, "--format", "json"],
            capture_output=True, text=True, timeout=20
        )
        data = json.loads(proc.stdout) if proc.stdout.strip() else {}
        dangers = []
        for res in data.get("Results", []):
            # Controller-level results
            for chk in (res.get("Results") or {}).values():
                if not chk.get("Success", True) and chk.get("Severity") == "danger":
                    dangers.append({"id": chk.get("ID"), "category": chk.get("Category"), "message": chk.get("Message")})
            # Pod-level results
            pod = res.get("PodResult") or {}
            for chk in (pod.get("Results") or {}).values():
                if not chk.get("Success", True) and chk.get("Severity") == "danger":
                    dangers.append({"id": chk.get("ID"), "category": chk.get("Category"), "message": chk.get("Message")})
            # Container-level results
            for c in pod.get("ContainerResults") or []:
                for chk in (c.get("Results") or {}).values():
                    if not chk.get("Success", True) and chk.get("Severity") == "danger":
                        dangers.append({"id": chk.get("ID"), "category": chk.get("Category"), "message": chk.get("Message")})
        # Deduplicate by check ID
        uniq = {d["id"]: d for d in dangers}
        return [uniq[k] for k in sorted(uniq)]
    finally:
        try:
            os.remove(mpath)
        except OSError:
            pass

def log_ev(ev: dict):
    with open(AUDIT_LOG, "a") as f:
        f.write(json.dumps(ev) + "\n")

class PolarisHandler(BaseHTTPRequestHandler):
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
        name = body.get("name", "deploy.yaml")
        manifest = body.get("manifest", "")
        src = self.client_address[0]

        dangers = audit_manifest(manifest)
        if dangers:
            STATS["blocked"] += 1
            STATS["danger_checks_total"] += len(dangers)
            ids = [d["id"] for d in dangers]
            log_ev({"ts": int(time.time()), "src": src, "name": name, "decision": "BLOCKED", "danger_ids": ids})
            return self._send(403, {"decision": "BLOCKED", "reason": "POLARIS_DANGER_VIOLATION", "danger_ids": ids, "details": dangers})

        req = urllib.request.Request(
            UPSTREAM_K8S,
            data=json.dumps({"name": name, "manifest": manifest, "auditor": "polaris-10.2.9"}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=10) as r:
            up = json.loads(r.read().decode())
        STATS["approved"] += 1
        log_ev({"ts": int(time.time()), "src": src, "name": name, "decision": "APPROVED", "danger_ids": []})
        return self._send(200, {"decision": "APPROVED", "name": name, "upstream": up})

    def log_message(self, *args):
        pass

if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 8080), PolarisHandler).serve_forever()
