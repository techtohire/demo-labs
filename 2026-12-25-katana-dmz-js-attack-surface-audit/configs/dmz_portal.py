#!/usr/bin/env python3
"""DMZ Corp Web Portal supporting 'vulnerable' (JS/robots/sitemap leaks) and 'hardened' modes on :8080."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os

MODE = os.environ.get("PORTAL_MODE", "vulnerable")

VULN_INDEX = """<!doctype html><html><head><title>Corp DMZ Portal</title>
<script src="/static/app.bundle.js"></script></head><body>
<h1>Corp Public Portal</h1>
<a href="/docs">API Docs</a> | <a href="/health">Health</a> | <a href="/pricing">Pricing</a>
</body></html>"""

HARDENED_INDEX = """<!doctype html><html><head><title>Corp DMZ Portal (Hardened)</title>
<script src="/static/app.bundle.js"></script></head><body>
<h1>Corp Public Portal</h1>
<a href="/docs">API Docs</a> | <a href="/health">Health</a> | <a href="/pricing">Pricing</a>
</body></html>"""

VULN_JS = """// Corp frontend bundle (unstripped internal dev endpoints!)
const PUBLIC_HEALTH = "/health";
const INTERNAL_USERS_API = "/api/v1/internal/users";
const INTERNAL_CFG_API = "/api/v1/internal/config";
const GRAPHQL_DEBUG = "/graphql/playground";
fetch(PUBLIC_HEALTH);
"""

HARDENED_JS = """// Corp hardened production bundle (internal dev endpoints stripped)
const PUBLIC_HEALTH = "/health";
const PUBLIC_DOCS = "/docs";
fetch(PUBLIC_HEALTH);
"""

VULN_ROBOTS = """User-agent: *
Disallow: /admin/debug-console
Sitemap: http://172.16.27.10:8080/sitemap.xml
"""

HARDENED_ROBOTS = """User-agent: *
Allow: /
"""

VULN_SITEMAP = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url><loc>http://172.16.27.10:8080/docs</loc></url>
  <url><loc>http://172.16.27.10:8080/swagger/openapi.json</loc></url>
</urlset>"""

HARDENED_SITEMAP = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url><loc>http://172.16.27.10:8080/docs</loc></url>
  <url><loc>http://172.16.27.10:8080/pricing</loc></url>
</urlset>"""

SENSITIVE_RESPONSES = {
    "/api/v1/internal/users": {"exposed": True, "users": ["admin@corp.example", "netops@corp.example"]},
    "/api/v1/internal/config": {"exposed": True, "bgp_asn": 65270, "vault_addr": "https://vault.internal"},
    "/graphql/playground": {"exposed": True, "introspection": "enabled"},
    "/admin/debug-console": {"exposed": True, "debug_mode": True},
    "/swagger/openapi.json": {"openapi": "3.0.0", "paths": {"/api/v1/internal/users": {}}},
}


class PortalHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        return

    def _send(self, code, ctype, text):
        data = text.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        p = self.path.split("?", 1)[0]
        if p == "/":
            self._send(200, "text/html", VULN_INDEX if MODE == "vulnerable" else HARDENED_INDEX)
            return
        if p == "/static/app.bundle.js":
            self._send(200, "application/javascript", VULN_JS if MODE == "vulnerable" else HARDENED_JS)
            return
        if p == "/robots.txt":
            self._send(200, "text/plain", VULN_ROBOTS if MODE == "vulnerable" else HARDENED_ROBOTS)
            return
        if p == "/sitemap.xml":
            self._send(200, "application/xml", VULN_SITEMAP if MODE == "vulnerable" else HARDENED_SITEMAP)
            return
        if p in ("/health", "/docs", "/pricing"):
            self._send(200, "application/json", json.dumps({"status": "ok", "mode": MODE, "path": p}))
            return
        if p in SENSITIVE_RESPONSES:
            if MODE == "vulnerable":
                self._send(200, "application/json", json.dumps(SENSITIVE_RESPONSES[p]))
            else:
                self._send(403, "application/json", json.dumps({"error": "forbidden_hardened_dmz", "path": p}))
            return
        self._send(404, "application/json", json.dumps({"error": "not_found"}))


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8080), PortalHandler).serve_forever()
