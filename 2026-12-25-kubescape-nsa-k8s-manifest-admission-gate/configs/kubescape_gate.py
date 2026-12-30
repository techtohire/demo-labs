#!/usr/bin/env python3
"""Air-gapped Kubescape v4.0.23 NSA Framework Admission Gate for Kubernetes manifests."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import json, os, subprocess, tempfile, time, urllib.request

UPSTREAM_K8S = "http://198.51.100.20:8080/v1/apply"
AUDIT_LOG = "/var/log/kubescape-gate-audit.jsonl"
CRITICAL_CONTROLS = {"C-0057", "C-0041", "C-0016", "C-0013"}
STATS = {"approved": 0, "blocked": 0, "failed_controls_total": 0}

def scan_manifest(yaml_text: str) -> list[dict]:
    with tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False) as tf:
        tf.write(yaml_text)
        mpath = tf.name
    out_json = mpath + ".json"
    try:
        subprocess.run(
            ["kubescape", "scan", "framework", "nsa", mpath, "--use-artifacts-from", "/etc/kubescape", "--format", "json", "--output", out_json],
            capture_output=True, text=True, timeout=30
        )
        data = json.loads(open(out_json).read()) if os.path.exists(out_json) else {}
        ctrls = data.get("summaryDetails", {}).get("controls", {})
        failed = []
        for cid, info in ctrls.items():
            st = info.get("statusInfo", {}).get("status") or info.get("status")
            if st == "failed" and cid in CRITICAL_CONTROLS:
                failed.append({"controlID": cid, "name": info.get("name", "")})
        return sorted(failed, key=lambda x: x["controlID"])
    finally:
        for p in (mpath, out_json):
            try:
                os.remove(p)
            except OSError:
                pass

def log_ev(ev: dict):
    with open(AUDIT_LOG, "a") as f:
        f.write(json.dumps(ev) + "\n")

class KubescapeHandler(BaseHTTPRequestHandler):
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
        name = body.get("name", "manifest.yaml")
        manifest = body.get("manifest", "")
        src = self.client_address[0]

        failed = scan_manifest(manifest)
        if failed:
            STATS["blocked"] += 1
            STATS["failed_controls_total"] += len(failed)
            ids = [f["controlID"] for f in failed]
            log_ev({"ts": int(time.time()), "src": src, "name": name, "decision": "BLOCKED", "controls": ids})
            return self._send(403, {"decision": "BLOCKED", "reason": "NSA_CONTROL_VIOLATION", "failed_controls": ids, "details": failed})

        req = urllib.request.Request(
            UPSTREAM_K8S,
            data=json.dumps({"name": name, "manifest": manifest, "scanner": "kubescape-4.0.23-nsa"}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=10) as r:
            up = json.loads(r.read().decode())
        STATS["approved"] += 1
        log_ev({"ts": int(time.time()), "src": src, "name": name, "decision": "APPROVED", "controls": []})
        return self._send(200, {"decision": "APPROVED", "name": name, "upstream": up})

    def log_message(self, *args):
        pass

if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 8080), KubescapeHandler).serve_forever()
