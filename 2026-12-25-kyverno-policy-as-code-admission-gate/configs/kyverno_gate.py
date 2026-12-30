#!/usr/bin/env python3
"""Forced Policy-as-Code Admission Gate powered by kyverno/kyverno CLI v1.20.0."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import json, os, re, subprocess, tempfile, time, urllib.request

UPSTREAM_API = "http://198.51.100.20:8080/v1/apply"
POLICY_FILE = "/etc/kyverno-policies.yaml"
AUDIT_LOG = "/var/log/kyverno-gate-audit.jsonl"
STATS = {"approved": 0, "blocked": 0, "rule_failures_total": 0}

def evaluate_kyverno(manifest_yaml: str) -> tuple[bool, list[str], str]:
    with tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False) as tf:
        tf.write(manifest_yaml)
        mpath = tf.name
    try:
        proc = subprocess.run(
            ["kyverno", "apply", POLICY_FILE, "--resource", mpath, "--table", "--detailed-results"],
            capture_output=True, text=True, timeout=20
        )
        out = proc.stdout + "\n" + proc.stderr
        failed_rules = []
        for line in out.splitlines():
            if "Fail" in line or "fail" in line:
                for rname in ("deny-privileged-containers", "deny-host-network", "require-pinned-image-tag"):
                    if rname in line and rname not in failed_rules:
                        failed_rules.append(rname)
        m = re.search(r"fail:\s*(\d+)", out)
        fail_cnt = int(m.group(1)) if m else len(failed_rules)
        passed = (fail_cnt == 0 and len(failed_rules) == 0 and proc.returncode == 0)
        return passed, sorted(failed_rules), out.strip()
    finally:
        try:
            os.remove(mpath)
        except OSError:
            pass

def log_ev(ev: dict):
    with open(AUDIT_LOG, "a") as f:
        f.write(json.dumps(ev) + "\n")

class KyvernoGateHandler(BaseHTTPRequestHandler):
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
        name = body.get("name", "pod.yaml")
        manifest = body.get("manifest", "")
        src = self.client_address[0]

        passed, failed_rules, raw_out = evaluate_kyverno(manifest)
        if not passed:
            STATS["blocked"] += 1
            STATS["rule_failures_total"] += max(1, len(failed_rules))
            log_ev({"ts": int(time.time()), "src": src, "name": name, "decision": "BLOCKED", "failed_rules": failed_rules})
            return self._send(403, {"decision": "BLOCKED", "reason": "KYVERNO_POLICY_DENIED", "failed_rules": failed_rules, "summary": raw_out[-300:]})

        req = urllib.request.Request(
            UPSTREAM_API,
            data=json.dumps({"name": name, "manifest": manifest, "engine": "kyverno-1.20.0"}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=10) as r:
            up = json.loads(r.read().decode())
        STATS["approved"] += 1
        log_ev({"ts": int(time.time()), "src": src, "name": name, "decision": "APPROVED", "failed_rules": []})
        return self._send(200, {"decision": "APPROVED", "name": name, "upstream": up})

    def log_message(self, *args):
        pass

if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 8080), KyvernoGateHandler).serve_forever()
