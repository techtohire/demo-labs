#!/usr/bin/env python3
"""Air-gapped ControlPlane Kubesec v2.15.0 Quantitative Risk-Scoring K8s Admission Gate."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import json, os, subprocess, tempfile, time, urllib.request

UPSTREAM_K8S = "http://198.51.100.20:8080/v1/apply"
AUDIT_LOG = "/var/log/kubesec-gate-audit.jsonl"
MIN_SCORE = 5
STATS = {"approved": 0, "blocked": 0, "critical_findings_total": 0}

def score_manifest(yaml_text: str) -> dict:
    with tempfile.NamedTemporaryFile("w", suffix=".yaml", delete=False) as tf:
        tf.write(yaml_text)
        mpath = tf.name
    try:
        proc = subprocess.run(
            ["kubesec", "scan", "--schema-location", "/etc/kubesec/schemas", mpath],
            capture_output=True, text=True, timeout=20
        )
        raw = json.loads(proc.stdout) if proc.stdout.strip() else []
        rep = raw[0] if isinstance(raw, list) and raw else {}
        score = int(rep.get("score", -999))
        scoring = rep.get("scoring") or {}
        crit = [{"id": c.get("id"), "points": c.get("points"), "reason": c.get("reason")} for c in (scoring.get("critical") or [])]
        passed = [p.get("id") for p in (scoring.get("passed") or [])]
        return {"score": score, "critical": crit, "passed": passed, "message": rep.get("message", "")}
    finally:
        try:
            os.remove(mpath)
        except OSError:
            pass

def log_ev(ev: dict):
    with open(AUDIT_LOG, "a") as f:
        f.write(json.dumps(ev) + "\n")

class KubesecHandler(BaseHTTPRequestHandler):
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

        res = score_manifest(manifest)
        if res["critical"] or res["score"] < MIN_SCORE:
            STATS["blocked"] += 1
            STATS["critical_findings_total"] += len(res["critical"])
            cids = [c["id"] for c in res["critical"]]
            log_ev({"ts": int(time.time()), "src": src, "name": name, "decision": "BLOCKED", "score": res["score"], "critical_ids": cids})
            return self._send(403, {"decision": "BLOCKED", "reason": "KUBESEC_RISK_SCORE_REJECTED", "score": res["score"], "min_required": MIN_SCORE, "critical_ids": cids, "details": res["critical"]})

        req = urllib.request.Request(
            UPSTREAM_K8S,
            data=json.dumps({"name": name, "manifest": manifest, "score": res["score"], "scanner": "kubesec-2.15.0"}).encode(),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=10) as r:
            up = json.loads(r.read().decode())
        STATS["approved"] += 1
        log_ev({"ts": int(time.time()), "src": src, "name": name, "decision": "APPROVED", "score": res["score"], "critical_ids": []})
        return self._send(200, {"decision": "APPROVED", "name": name, "score": res["score"], "passed": res["passed"], "upstream": up})

    def log_message(self, *args):
        pass

if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 8080), KubesecHandler).serve_forever()
