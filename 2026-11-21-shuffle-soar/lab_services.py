#!/usr/bin/env python3
"""Local Mock NGFW, Threat Intel, and SOC Ticket API for Shuffle SOAR Lab.
Uses RFC 5737 documentation IPs and lab.internal hostnames only.
"""
import json
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import urlparse

BLOCKLIST = []
TICKETS = []

THREAT_INTEL = {
    "198.51.100.42": {
        "ip": "198.51.100.42",
        "risk_score": 95,
        "verdict": "malicious",
        "category": "C2_BEACON",
        "asn": "AS64512-LAB-EXTERNAL",
        "source": "local-ti-feed.lab.internal",
    },
    "203.0.113.77": {
        "ip": "203.0.113.77",
        "risk_score": 88,
        "verdict": "malicious",
        "category": "SSH_BRUTEFORCE",
        "asn": "AS64513-LAB-EXTERNAL",
        "source": "local-ti-feed.lab.internal",
    },
    "192.0.2.15": {
        "ip": "192.0.2.15",
        "risk_score": 12,
        "verdict": "benign",
        "category": "INTERNAL_SCANNER",
        "asn": "AS64500-LAB-CORP",
        "source": "local-ti-feed.lab.internal",
    },
}


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, payload):
        body = json.dumps(payload, indent=2).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/health":
            return self._send(200, {"status": "ok", "service": "soar-lab-services"})
        if path == "/api/v1/firewall/blocklist":
            return self._send(200, {"count": len(BLOCKLIST), "blocked_ips": BLOCKLIST})
        if path == "/api/v1/tickets":
            return self._send(200, {"count": len(TICKETS), "tickets": TICKETS})
        if path.startswith("/api/v1/ti/ip/"):
            ip = path.split("/api/v1/ti/ip/", 1)[1].strip("/")
            rec = THREAT_INTEL.get(
                ip,
                {
                    "ip": ip,
                    "risk_score": 25,
                    "verdict": "unknown",
                    "category": "UNCLASSIFIED",
                    "asn": "AS64599-LAB",
                    "source": "local-ti-feed.lab.internal",
                },
            )
            return self._send(200, rec)
        return self._send(404, {"error": "not found", "path": path})

    def do_POST(self):
        path = urlparse(self.path).path
        length = int(self.headers.get("Content-Length", "0") or "0")
        raw = self.rfile.read(length).decode("utf-8", errors="replace")
        try:
            data = json.loads(raw) if raw.strip() else {}
        except json.JSONDecodeError:
            data = {"raw": raw}

        ts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
        if path == "/api/v1/firewall/block":
            entry = {
                "ip": data.get("ip", "unknown"),
                "reason": data.get("reason", "SOAR automated block"),
                "device": data.get("device", "edge-fw-01.lab.internal"),
                "blocked_at": ts,
            }
            BLOCKLIST.append(entry)
            return self._send(201, {"status": "blocked", "entry": entry})

        if path == "/api/v1/tickets":
            ticket = {
                "ticket_id": f"SOC-{1000 + len(TICKETS) + 1}",
                "severity": data.get("severity", "medium"),
                "title": data.get("title", "SOAR Escalation"),
                "source_ip": data.get("source_ip", "unknown"),
                "created_at": ts,
            }
            TICKETS.append(ticket)
            return self._send(201, {"status": "created", "ticket": ticket})

        if path == "/api/v1/reset":
            BLOCKLIST.clear()
            TICKETS.clear()
            return self._send(200, {"status": "reset"})

        return self._send(404, {"error": "not found", "path": path})


if __name__ == "__main__":
    srv = HTTPServer(("0.0.0.0", 8899), Handler)
    print("SOAR Lab Services listening on http://0.0.0.0:8899", flush=True)
    srv.serve_forever()
