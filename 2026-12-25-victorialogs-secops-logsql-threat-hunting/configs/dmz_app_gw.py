#!/usr/bin/env python3
"""DMZ Application Gateway (:8080) with live structured NDJSON security log streaming to VictoriaLogs (:9428)."""
import http.server
import json
import os
import time
import urllib.parse
import urllib.request

VLOGS_URL = os.environ.get(
    "VLOGS_URL",
    "http://10.32.10.10:9428/insert/jsonline?_stream_fields=service,event_type&_msg_field=_msg",
)


def ship_log(record: dict):
    payload = (json.dumps(record) + "\n").encode("utf-8")
    req = urllib.request.Request(VLOGS_URL, data=payload, headers={"Content-Type": "application/stream+json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=2) as resp:
            resp.read()
    except Exception:
        pass


class DMZHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        return

    def _emit(self, code: int, body: dict, event_type: str, mitre_id: str, msg: str):
        src_ip = self.client_address[0]
        rec = {
            "_time": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "service": "dmz-app-gw",
            "event_type": event_type,
            "mitre_id": mitre_id,
            "src_ip": src_ip,
            "path": self.path,
            "status": str(code),
            "_msg": msg,
        }
        ship_log(rec)
        raw = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        raw_q = urllib.parse.unquote_plus(self.path).upper()
        if any(sig in raw_q for sig in ("UNION", "SELECT", "../", "/ETC/PASSWD", "OR 1=1")):
            return self._emit(
                403,
                {"error": "waf_blocked", "mitre": "T1190"},
                "waf_sqli_probe",
                "T1190",
                f"WAF blocked exploit probe from {self.client_address[0]} path={self.path}",
            )
        if parsed.path == "/health":
            return self._emit(200, {"status": "ok", "service": "dmz-app-gw"}, "health_ok", "NONE", "DMZ health check 200 OK")
        return self._emit(200, {"status": "ok", "page": parsed.path}, "web_access", "NONE", f"Allowed GET {parsed.path}")

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        body = self.rfile.read(length).decode("utf-8", errors="ignore")
        if self.path == "/api/login":
            return self._emit(
                401,
                {"error": "invalid_credentials", "mitre": "T1110"},
                "auth_bruteforce",
                "T1110",
                f"Failed login attempt from {self.client_address[0]} payload={body[:48]}",
            )
        return self._emit(200, {"status": "accepted"}, "api_post", "NONE", f"Accepted POST {self.path}")


if __name__ == "__main__":
    srv = http.server.ThreadingHTTPServer(("0.0.0.0", 8080), DMZHandler)
    srv.serve_forever()
