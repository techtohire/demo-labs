#!/usr/bin/env python3
"""Private Internal Application (:9000) returning sensitive payload only reachable via HQ-GOST-GW mTLS tunnel."""
import http.server
import json
import time

LOG_PATH = "/tmp/private_app.jsonl"


class SecretAppHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        return

    def do_GET(self):
        rec = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "client_ip": self.client_address[0],
            "path": self.path,
            "status": 200,
        }
        with open(LOG_PATH, "a") as fh:
            fh.write(json.dumps(rec) + "\n")
        payload = {
            "status": "ok",
            "secret": "TOP_SECRET_PAYLOAD_GOST_MTLS_VERIFIED",
            "seen_proxy_ip": self.client_address[0],
            "tunnel": "gost-v3.3.3-mtls",
        }
        raw = json.dumps(payload).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


if __name__ == "__main__":
    srv = http.server.ThreadingHTTPServer(("0.0.0.0", 9000), SecretAppHandler)
    srv.serve_forever()
