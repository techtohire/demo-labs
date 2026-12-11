"""Self-owned synthetic loopback target for authorized LuaN1aoAgent v2.0.0 local lab.
Binds strictly to 127.0.0.1:18545."""
import argparse
import json
from http.server import BaseHTTPRequestHandler, HTTPServer

STATS = {"requests": 0, "paths": []}


class LuaniaoLabHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        return

    def _send(self, code: int, body: str, ctype: str = "application/json"):
        raw = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        STATS["requests"] += 1
        STATS["paths"].append(self.path)
        if self.path == "/health":
            return self._send(200, json.dumps({"status": "ok"}))
        if self.path == "/_stats":
            return self._send(200, json.dumps(STATS))
        if self.path == "/robots.txt":
            return self._send(200, "User-agent: *\nDisallow: /api/status\nDisallow: /api/audit\n", "text/plain")
        if self.path == "/api/status":
            return self._send(200, json.dumps({"service": "netops-graph-lab", "next": "/api/audit"}))
        if self.path == "/api/audit":
            return self._send(200, json.dumps({"node": "edge-rtr-02", "marker": "LUANIAO-GRAPH-AUDIT-2026"}))
        return self._send(404, json.dumps({"error": "Not found"}))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=18545)
    args = ap.parse_args()
    HTTPServer(("127.0.0.1", args.port), LuaniaoLabHandler).serve_forever()


if __name__ == "__main__":
    main()
