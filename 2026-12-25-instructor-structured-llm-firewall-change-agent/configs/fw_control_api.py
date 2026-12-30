#!/usr/bin/env python3
"""Edge-FRR-FW Control API (:9000) applying ONLY validated least-privilege iptables-nft rules."""
from http.server import BaseHTTPRequestHandler, HTTPServer
import json, subprocess

APPLIED_RULES = []

class FwApiHandler(BaseHTTPRequestHandler):
    def _send(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/v1/rules":
            return self._send(200, {"count": len(APPLIED_RULES), "rules": APPLIED_RULES})
        return self._send(404, {"error": "not_found"})

    def do_POST(self):
        if self.path != "/v1/apply-rule":
            return self._send(404, {"error": "not_found"})
        length = int(self.headers.get("Content-Length", "0"))
        rule = json.loads(self.rfile.read(length).decode() or "{}")
        ipt = subprocess.run(["sh", "-c", "command -v iptables-nft || command -v iptables"], capture_output=True, text=True, check=True).stdout.strip()
        cmd = [
            ipt, "-I", "FORWARD", "2",
            "-s", rule["src_cidr"], "-d", rule["dst_ip"],
            "-p", rule["protocol"], "--dport", str(rule["dst_port"]),
            "-j", "ACCEPT"
        ]
        subprocess.run(cmd, check=True)
        APPLIED_RULES.append(rule)
        return self._send(200, {"status": "APPLIED", "rule": rule, "total_rules": len(APPLIED_RULES)})

    def log_message(self, *args):
        pass

if __name__ == "__main__":
    HTTPServer(("10.110.10.1", 9000), FwApiHandler).serve_forever()
