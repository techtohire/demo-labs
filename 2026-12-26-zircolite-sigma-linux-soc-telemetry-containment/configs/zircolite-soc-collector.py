#!/usr/bin/env python3
"""Zircolite v4.12.0 Live Sigma Detection & Automated Firewall Containment Service (10.152.30.10:9100).
- POST /ingest : appends incoming JSON telemetry from DMZ-App-Sensor into /var/log/soc-events.jsonl
- POST /hunt   : executes real `/opt/zirc/Zircolite -e /var/log/soc-events.jsonl -r /opt/zirc/rules/rules_linux.json -j`
                 and optionally triggers authenticated containment on Edge-FRR-FW (:9000/contain-ip)
"""
import json
import os
import subprocess
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("SOC_PORT", "9100"))
ZIRC_BIN = os.environ.get("ZIRC_BIN", "/opt/zirc/Zircolite")
ZIRC_RULES = os.environ.get("ZIRC_RULES", "/opt/zirc/rules/rules_linux.json")
EVENTS_FILE = os.environ.get("EVENTS_FILE", "/var/log/soc-events.jsonl")
DETECTIONS_FILE = os.environ.get("DETECTIONS_FILE", "/var/log/zircolite-detections.json")
CONTAIN_URL = os.environ.get("CONTAIN_URL", "http://10.152.30.1:9000/contain-ip")
CONTAIN_TOKEN = os.environ.get("CONTAIN_TOKEN", "lab-zircolite-soc-2026")
LOCK = threading.Lock()


class ZircoliteSOCHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def _send(self, code: int, obj: dict):
        raw = json.dumps(obj, indent=2).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        if self.path == "/health":
            count = 0
            if os.path.exists(EVENTS_FILE):
                count = sum(1 for ln in open(EVENTS_FILE) if ln.strip())
            self._send(200, {"status": "ok", "engine": "wagga40/Zircolite v4.12.0", "ingested_events": count})
            return
        self._send(404, {"error": "not_found"})

    def do_POST(self):
        if self.path == "/ingest":
            n = int(self.headers.get("Content-Length", "0"))
            ev = json.loads(self.rfile.read(n).decode("utf-8") or "{}")
            with LOCK:
                os.makedirs(os.path.dirname(EVENTS_FILE), exist_ok=True)
                with open(EVENTS_FILE, "a") as f:
                    f.write(json.dumps(ev) + "\n")
                total = sum(1 for ln in open(EVENTS_FILE) if ln.strip())
            self._send(200, {"status": "ingested", "total_events": total})
            return

        if self.path.startswith("/hunt"):
            auto_contain = "contain=1" in self.path
            with LOCK:
                if os.path.exists(DETECTIONS_FILE):
                    os.unlink(DETECTIONS_FILE)
                p = subprocess.run(
                    [ZIRC_BIN, "-e", EVENTS_FILE, "-r", ZIRC_RULES, "-j", "-o", DETECTIONS_FILE, "--no-event-filter"],
                    capture_output=True,
                    text=True,
                    timeout=60,
                )
                detections = json.load(open(DETECTIONS_FILE)) if os.path.exists(DETECTIONS_FILE) else []

            contained = []
            if auto_contain:
                suspects = {}
                for d in detections:
                    lvl = str(d.get("rule_level", "")).lower()
                    if lvl in ("critical", "high"):
                        for m in d.get("matches", []):
                            sip = m.get("SourceIp")
                            if sip:
                                suspects.setdefault(sip, d.get("title", "Sigma Alert"))
                for sip, title in suspects.items():
                    req = urllib.request.Request(
                        CONTAIN_URL,
                        data=json.dumps({"ip": sip, "rule": title}).encode("utf-8"),
                        method="POST",
                        headers={"Content-Type": "application/json", "X-Auth-Token": CONTAIN_TOKEN},
                    )
                    with urllib.request.urlopen(req, timeout=10) as r:
                        contained.append(json.loads(r.read().decode()))

            summary = [
                {
                    "title": d.get("title"),
                    "level": d.get("rule_level"),
                    "count": d.get("count"),
                    "tags": d.get("tags", []),
                }
                for d in detections
            ]
            self._send(200, {
                "zircolite_rc": p.returncode,
                "rules_matched": len(detections),
                "detections": summary,
                "contained": contained,
            })
            return

        self._send(404, {"error": "not_found"})

    def log_message(self, fmt, *args):
        pass


class ReusableHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True


if __name__ == "__main__":
    srv = ReusableHTTPServer(("0.0.0.0", PORT), ZircoliteSOCHandler)
    print(f"Zircolite-SOC-Collector listening on 0.0.0.0:{PORT}", flush=True)
    srv.serve_forever()
