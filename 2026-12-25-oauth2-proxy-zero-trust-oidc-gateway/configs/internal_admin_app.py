#!/usr/bin/env python3
"""Protected Internal Admin App on 10.250.30.10:8080 behind OAuth2-Proxy."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json


class AdminAppHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        return

    def _json(self, code, obj):
        body = json.dumps(obj, indent=2).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        fwd_email = self.headers.get("X-Forwarded-Email", "")
        fwd_user = self.headers.get("X-Forwarded-User", "")
        peer_ip = self.client_address[0]

        if self.path == "/health":
            self._json(200, {"status": "ok", "service": "internal-admin-app"})
            return

        if not fwd_email:
            self._json(401, {"error": "missing_zero_trust_identity_headers", "peer_ip": peer_ip})
            return

        self._json(
            200,
            {
                "access": "GRANTED_VIA_OAUTH2_PROXY",
                "verified_email": fwd_email,
                "verified_user": fwd_user,
                "proxied_by_ip": peer_ip,
                "path": self.path,
                "internal_secret_record": "BGP-CORE-ROUTING-VAULT-OK",
            },
        )


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8080), AdminAppHandler).serve_forever()
