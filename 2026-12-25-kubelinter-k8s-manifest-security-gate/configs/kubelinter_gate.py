#!/usr/bin/env python3
"""Air-gapped Red Hat StackRox KubeLinter v0.8.3 K8s Security Admission Gate."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import json, os, subprocess, tempfile, time, urllib.request

UPSTREAM_K8S = "http://198.51.100.20:8080/v1/apply"
AUDIT_LOG = "/var/log/kubelinter-gate-audit.jsonl"
STATS = {"approved": 0, "blocked": 0, "checks_failed_total": 0}

def lint_manifest(yaml_text: str) -> list[dict]:
    with tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False) as tf:
        tf.write(yaml_text)
        mpath = tf.name
    try:
        proc = subprocess.run(
            ["kube-linter", "lint", mpath, "--format", "json",
             "--do-not-auto-add-defaults",
             "--include", "privileged-container",
             "--include", "privilege-escalation-container",
             "--include", "run-as-non-root",
             "--include", "no-read-only-root-fs",
             "--include", "host-network",
             "--include", "latest-tag"],
            capture_output=True, text=True, timeout=20
        )
        data = json.loads(proc.stdout) if proc.stdout.strip() else {}
        reports = data.get("Reports") or []
        findings = []
        for rep in reports:
            findings.append({
                "check": rep.get("Check", ""),
                "message": (rep.get("Diagnostic") or {}).get("Message", ""),
                "remediation": rep.get("Remediation", "")
            })
        return sorted(findings, key=lambda x: x["check"])
    finally:
        try:
            os.remove(mpath)
        except OSError:
            pass

def log_ev(ev: dict):
    with open(AUDIT_LOG, "a") as f:
        f.write(json.dumps(ev) + "\n")

class KubeLinterHandler(BaseHTTPRequestHandler):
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

        findings = lint_manifest(manifest)
        if findings:
            STATS["blocked"] += 1
            STATS["checks_failed_total"] += len(findings)
            checks = sorted(set(f["check"] for f in findings))
            log_ev({"ts": int(time.time()), "src": src, "name": name, "decision": "BLOCKED", "checks": checks})
            return self._send(403, {"decision": "BLOCKED", "reason": "KUBELINTER_POLICY_VIOLATION", "failed_checks": checks, "findings": findings})

        req = urllib.request.Request(
            UPSTREAM_K8S,
            data=json.dumps({"name": name, "manifest": manifest, "linter": "kube-linter-0.8.3"}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=10) as r:
            up = json.loads(r.read().decode())
        STATS["approved"] += 1
        log_ev({"ts": int(time.time()), "src": src, "name": name, "decision": "APPROVED", "checks": []})
        return self._send(200, {"decision": "APPROVED", "name": name, "upstream": up})

    def log_message(self, *args):
        pass

if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 8080), KubeLinterHandler).serve_forever()
