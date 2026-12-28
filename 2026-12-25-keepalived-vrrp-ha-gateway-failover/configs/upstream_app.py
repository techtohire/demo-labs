#!/usr/bin/env python3
"""configs/upstream_app.py — Lightweight WAN HTTP echo API on Upstream-App (172.16.38.10:8080).

Reports the exact SNAT source IP seen at the WAN tier so LAN-Host probes prove
whether GW-Primary (172.16.38.2) or GW-Backup (172.16.38.3) forwarded the VIP flow.
"""
import json
from http.server import BaseHTTPRequestHandler, HTTPServer

GATEWAY_MAP = {
    "172.16.38.2": "GW-Primary",
    "172.16.38.3": "GW-Backup",
}
HIT_COUNT = 0


class WhoAmIHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        global HIT_COUNT
        HIT_COUNT += 1
        client_ip = self.client_address[0]
        body = {
            "status": "ok",
            "path": self.path,
            "client_ip": client_ip,
            "active_gateway": GATEWAY_MAP.get(client_ip, "Direct-Unknown"),
            "hit": HIT_COUNT,
        }
        raw = json.dumps(body).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, fmt, *args):
        return


if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 8080), WhoAmIHandler).serve_forever()
