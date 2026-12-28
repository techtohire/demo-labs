#!/usr/bin/env python3
"""configs/wan_targets.py — Multi-vhost WAN target server on 198.51.100.10:80.

Tracks exact per-Host hit counters so verification proves allowed domains reached WAN
through Squid while blocked exfiltration domains had 0 WAN hits!
"""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HOST_HITS = {}


class WanTargetHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def do_GET(self):
        host = (self.headers.get("Host") or "unknown").split(":")[0].lower()
        if self.path == "/__stats":
            raw = json.dumps({"status": "ok", "host_hits": HOST_HITS}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return
        HOST_HITS[host] = HOST_HITS.get(host, 0) + 1
        body = {
            "status": "ok",
            "target_host": host,
            "path": self.path,
            "via_header": self.headers.get("Via", "DIRECT"),
            "x_forwarded_for": self.headers.get("X-Forwarded-For", "DIRECT"),
            "hits": HOST_HITS[host],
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
    ThreadingHTTPServer(("0.0.0.0", 80), WanTargetHandler).serve_forever()
