#!/usr/bin/env python3
"""DMZ Corp API (:8080) publishing MITRE T1110 & T1190 alerts to ntfy with a write-only Bearer token."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from collections import defaultdict
import json
import os
import threading
import urllib.parse
import urllib.request

NTFY_URL = os.environ.get("NTFY_URL", "http://10.28.30.10:8085/soc-alerts")
TOKEN = os.environ["NTFY_DMZ_TOKEN"]

LOCK = threading.Lock()
AUTH_FAILS = defaultdict(int)
SQLI_HITS = defaultdict(int)
SENT = set()


def publish(title, message, priority, tags):
    req = urllib.request.Request(
        NTFY_URL,
        data=message.encode("utf-8"),
        method="POST",
        headers={
            "Authorization": f"Bearer {TOKEN}",
            "Title": title,
            "Priority": str(priority),
            "Tags": tags,
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=3) as resp:
            resp.read()
    except Exception:
        pass


class DmzSensorHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        return

    def _json(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        src = self.client_address[0]
        q = urllib.parse.unquote(parsed.query).lower()

        if parsed.path == "/health":
            self._json(200, {"status": "ok", "service": "dmz-web-app"})
            return

        if "union" in q or "or 1=1" in q or "../" in urllib.parse.unquote(self.path):
            fire = False
            with LOCK:
                SQLI_HITS[src] += 1
                cnt = SQLI_HITS[src]
                if cnt >= 5 and ("sqli", src) not in SENT:
                    SENT.add(("sqli", src))
                    fire = True
            if fire:
                publish(
                    "[MITRE T1190] CRITICAL SQLi Exploit Burst on DMZ-Web-App",
                    f"Blocked {cnt} SQLi/traversal probes from {src} targeting DMZ Corp API.",
                    5,
                    "rotating_light,mitre-t1190,dmz-waf",
                )
            self._json(403, {"error": "sqli_blocked"})
            return

        if parsed.path == "/api/login":
            fire = False
            with LOCK:
                AUTH_FAILS[src] += 1
                cnt = AUTH_FAILS[src]
                if cnt >= 10 and ("auth", src) not in SENT:
                    SENT.add(("auth", src))
                    fire = True
            if fire:
                publish(
                    "[MITRE T1110] Credential Stuffing Brute-Force Spike",
                    f"Detected {cnt} consecutive HTTP 401 login failures from {src}.",
                    4,
                    "shield,mitre-t1110,dmz-waf",
                )
            self._json(401, {"authenticated": False})
            return

        self._json(404, {"error": "not_found"})


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8080), DmzSensorHandler).serve_forever()
