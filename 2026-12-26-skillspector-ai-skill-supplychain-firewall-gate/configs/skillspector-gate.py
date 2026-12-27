#!/usr/bin/env python3
"""Inline NVIDIA SkillSpector v2.14.0 AI Skill Supply-Chain Inspection Gate (10.149.30.10:9000).
Fetches requested skill ZIPs from upstream Skill-Registry-Origin (10.149.20.10:8080),
runs real `skillspector scan --no-llm --format json`, forwards SAFE skills (HTTP 200),
and quarantines malicious/risky skills (HTTP 403) while recording SOC JSONL alerts.
"""
import json
import os
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
import zipfile
from http.server import BaseHTTPRequestHandler, HTTPServer

HOST = os.environ.get("GATE_HOST", "0.0.0.0")
PORT = int(os.environ.get("GATE_PORT", "9000"))
UPSTREAM = os.environ.get("SKILL_REGISTRY_URL", "http://10.149.20.10:8080").rstrip("/")
PY_BIN = os.environ.get("SKILLSPECTOR_PY", "/opt/ss/py312/bin/python3")
SITE_DIR = os.environ.get("SKILLSPECTOR_SITE", "/opt/ss/site")
ALERT_LOG = os.environ.get("SKILLSPECTOR_ALERTS", "/var/log/skillspector-alerts.jsonl")
MAX_SAFE_SCORE = int(os.environ.get("MAX_SAFE_SCORE", "0"))


def scan_skill_zip(skill_name: str, zip_bytes: bytes) -> dict:
    with tempfile.TemporaryDirectory(prefix="ss_gate_") as tmpd:
        extract_dir = os.path.join(tmpd, "skill")
        os.makedirs(extract_dir, exist_ok=True)
        zpath = os.path.join(tmpd, skill_name)
        with open(zpath, "wb") as f:
            f.write(zip_bytes)
        with zipfile.ZipFile(zpath, "r") as zf:
            zf.extractall(extract_dir)
        report_path = os.path.join(tmpd, "report.json")
        env = os.environ.copy()
        env["PYTHONPATH"] = SITE_DIR
        cmd = [
            PY_BIN,
            "-c",
            (
                "import sys; "
                f"sys.argv=['skillspector','scan',{extract_dir!r},'--no-llm','--format','json','--output',{report_path!r}]; "
                "from skillspector.cli import app; app()"
            ),
        ]
        p = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=60)
        if not os.path.exists(report_path):
            return {
                "error": "scanner_failed",
                "rc": p.returncode,
                "stderr": (p.stdout + p.stderr)[-500:],
                "risk_assessment": {"score": 100, "severity": "CRITICAL", "recommendation": "DO_NOT_INSTALL"},
                "issues": [],
            }
        with open(report_path) as f:
            rep = json.load(f)
        rep["_cli_rc"] = p.returncode
        return rep


def append_alert(record: dict):
    os.makedirs(os.path.dirname(ALERT_LOG), exist_ok=True)
    with open(ALERT_LOG, "a") as f:
        f.write(json.dumps(record) + "\n")


class GateHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _send_json(self, code: int, obj: dict, extra_headers=None):
        raw = json.dumps(obj, indent=2).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Connection", "close")
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if self.path == "/health":
            self._send_json(200, {"status": "ok", "engine": "NVIDIA/SkillSpector v2.14.0", "upstream": UPSTREAM})
            return

        if self.path == "/alerts":
            alerts = []
            if os.path.exists(ALERT_LOG):
                with open(ALERT_LOG) as f:
                    for line in f:
                        if line.strip():
                            alerts.append(json.loads(line))
            self._send_json(200, {"count": len(alerts), "alerts": alerts})
            return

        if self.path.startswith("/fetch/"):
            skill_name = os.path.basename(self.path[len("/fetch/"):])
            try:
                with urllib.request.urlopen(f"{UPSTREAM}/skills/{skill_name}", timeout=15) as r:
                    zip_bytes = r.read()
            except urllib.error.HTTPError as e:
                self._send_json(e.code, {"error": "upstream_error", "skill": skill_name, "status": e.code})
                return
            except Exception as e:
                self._send_json(502, {"error": "upstream_unreachable", "detail": str(e)})
                return

            t0 = time.time()
            rep = scan_skill_zip(skill_name, zip_bytes)
            elapsed = round(time.time() - t0, 2)
            ra = rep.get("risk_assessment", {})
            score = int(ra.get("score", 100))
            severity = ra.get("severity", "CRITICAL")
            recommendation = ra.get("recommendation", "DO_NOT_INSTALL")
            issues = rep.get("issues", [])
            categories = sorted({i.get("category", "unknown") for i in issues})

            if score <= MAX_SAFE_SCORE and recommendation == "SAFE" and len(issues) == 0:
                self.send_response(200)
                self.send_header("Content-Type", "application/zip")
                self.send_header("Content-Length", str(len(zip_bytes)))
                self.send_header("X-SkillSpector-Verdict", "SAFE")
                self.send_header("X-SkillSpector-Score", str(score))
                self.send_header("X-SkillSpector-Scan-Sec", str(elapsed))
                self.send_header("Connection", "close")
                self.end_headers()
                self.wfile.write(zip_bytes)
                return

            alert = {
                "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "action": "QUARANTINED",
                "client_ip": self.client_address[0],
                "skill": skill_name,
                "risk_score": score,
                "severity": severity,
                "recommendation": recommendation,
                "issue_count": len(issues),
                "categories": categories,
                "scan_seconds": elapsed,
                "top_findings": [
                    {
                        "id": i.get("id"),
                        "severity": i.get("severity"),
                        "category": i.get("category"),
                        "pattern": i.get("pattern"),
                        "file": (i.get("location") or {}).get("file"),
                    }
                    for i in issues[:5]
                ],
            }
            append_alert(alert)
            self._send_json(
                403,
                alert,
                extra_headers={
                    "X-SkillSpector-Verdict": recommendation,
                    "X-SkillSpector-Score": str(score),
                },
            )
            return

        self._send_json(404, {"error": "not_found"})

    def log_message(self, fmt, *args):
        pass


class ReusableHTTPServer(HTTPServer):
    allow_reuse_address = True


if __name__ == "__main__":
    srv = ReusableHTTPServer((HOST, PORT), GateHandler)
    print(f"SkillSpector-Gate listening on http://{HOST}:{PORT} -> upstream {UPSTREAM}", flush=True)
    srv.serve_forever()
