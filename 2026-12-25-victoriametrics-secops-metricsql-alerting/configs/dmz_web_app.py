#!/usr/bin/env python3
"""DMZ Corp API exposing native Prometheus/MetricsQL security telemetry on :8080."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from collections import defaultdict
import json
import threading
import urllib.parse

LOCK = threading.Lock()
HTTP_REQUESTS = defaultdict(int)
AUTH_FAILURES = defaultdict(int)
SQLI_PROBES = defaultdict(int)


class SecOpsAppHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        return

    def _send_json(self, code, payload):
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        query = parsed.query.lower()
        src_ip = self.client_address[0]

        if path == "/metrics":
            lines = [
                "# HELP secops_http_requests_total Total HTTP requests handled by DMZ Corp API",
                "# TYPE secops_http_requests_total counter",
            ]
            with LOCK:
                for (p, status), val in sorted(HTTP_REQUESTS.items()):
                    lines.append(f'secops_http_requests_total{{path="{p}",status="{status}"}} {val}')
                lines.append("# HELP secops_auth_failures_total Failed authentication attempts by source IP")
                lines.append("# TYPE secops_auth_failures_total counter")
                for ip, val in sorted(AUTH_FAILURES.items()):
                    lines.append(f'secops_auth_failures_total{{src_ip="{ip}"}} {val}')
                lines.append("# HELP secops_sqli_probes_total Blocked SQLi or path traversal probes by source IP")
                lines.append("# TYPE secops_sqli_probes_total counter")
                for ip, val in sorted(SQLI_PROBES.items()):
                    lines.append(f'secops_sqli_probes_total{{src_ip="{ip}"}} {val}')
            data = ("\n".join(lines) + "\n").encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; version=0.0.4")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return

        if path == "/health":
            with LOCK:
                HTTP_REQUESTS[("/health", "200")] += 1
            self._send_json(200, {"status": "ok", "service": "dmz-corp-api"})
            return

        if "union" in query or "or 1=1" in urllib.parse.unquote(query) or "../" in urllib.parse.unquote(self.path) or path.startswith("/admin"):
            with LOCK:
                HTTP_REQUESTS[(path, "403")] += 1
                SQLI_PROBES[src_ip] += 1
            self._send_json(403, {"error": "blocked_by_dmz_waf_policy", "src_ip": src_ip})
            return

        if path == "/api/login":
            token = self.headers.get("X-Lab-Auth", "")
            if token == "valid-session-token":
                with LOCK:
                    HTTP_REQUESTS[("/api/login", "200")] += 1
                self._send_json(200, {"authenticated": True})
            else:
                with LOCK:
                    HTTP_REQUESTS[("/api/login", "401")] += 1
                    AUTH_FAILURES[src_ip] += 1
                self._send_json(401, {"authenticated": False, "reason": "invalid_credentials"})
            return

        with LOCK:
            HTTP_REQUESTS[(path, "404")] += 1
        self._send_json(404, {"error": "not_found"})


if __name__ == "__main__":
    srv = ThreadingHTTPServer(("0.0.0.0", 8080), SecOpsAppHandler)
    srv.serve_forever()
