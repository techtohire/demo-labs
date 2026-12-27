"""Mitmproxy v12.3.2 Python DLP & Secret-Exfiltration Inspection Addon + Embedded Authenticated Policy API (:9090)."""
import http.server as http_server
import json
import os
import pathlib
import re
import threading
import time
from mitmproxy import http

POLICY_FILE = pathlib.Path(os.environ.get("DLP_POLICY_FILE", "/etc/mitmproxy/dlp-policy.json"))
LOG_FILE = pathlib.Path(os.environ.get("DLP_LOG_FILE", "/var/log/mitmproxy-dlp.jsonl"))
API_KEY = os.environ.get("DLP_API_KEY", "mitm-dlp-policy-2026")
API_PORT = int(os.environ.get("DLP_API_PORT", "9090"))

BASE_RULES = [
    {"id": "aws_access_key_id", "pattern": r"AKIA[0-9A-Z]{16}"},
    {"id": "prod_bearer_secret", "pattern": r"sk-prod-[A-Za-z0-9_-]{8,}"},
    {"id": "private_key_block", "pattern": r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"},
]

POLICY_LOCK = threading.Lock()


def write_policy(rules: list):
    POLICY_FILE.parent.mkdir(parents=True, exist_ok=True)
    POLICY_FILE.write_text(json.dumps({"rules": rules}, indent=2) + "\n")


def load_rules() -> list:
    with POLICY_LOCK:
        if not POLICY_FILE.exists():
            write_policy(list(BASE_RULES))
        try:
            data = json.loads(POLICY_FILE.read_text())
            if isinstance(data.get("rules"), list):
                return data["rules"]
        except Exception:
            pass
        return list(BASE_RULES)


def append_log(entry: dict):
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    with LOG_FILE.open("a") as f:
        f.write(json.dumps(entry) + "\n")


class PolicyAPIHandler(http_server.BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass

    def _send(self, code: int, obj: dict):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _auth_ok(self) -> bool:
        return self.headers.get("X-API-Key") == API_KEY

    def do_GET(self):
        if self.path == "/dlp-policy":
            if not self._auth_ok():
                self._send(401, {"error": "unauthorized"})
                return
            self._send(200, {"rules": load_rules()})
        else:
            self._send(404, {"error": "not_found"})

    def do_POST(self):
        if self.path != "/dlp-policy":
            self._send(404, {"error": "not_found"})
            return
        if not self._auth_ok():
            self._send(401, {"error": "unauthorized"})
            return
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads((self.rfile.read(length) or b"{}").decode())
        action = body.get("action")
        with POLICY_LOCK:
            if action == "reset":
                write_policy(list(BASE_RULES))
                self._send(200, {"status": "reset", "rules_count": len(BASE_RULES)})
            elif action == "add_rule" and body.get("id") and body.get("pattern"):
                cur = json.loads(POLICY_FILE.read_text()).get("rules", list(BASE_RULES)) if POLICY_FILE.exists() else list(BASE_RULES)
                cur = [r for r in cur if r["id"] != body["id"]]
                cur.append({"id": body["id"], "pattern": body["pattern"]})
                write_policy(cur)
                self._send(200, {"status": "updated", "rules_count": len(cur)})
            else:
                self._send(400, {"error": "invalid_request"})


def start_policy_api():
    write_policy(list(BASE_RULES))
    srv = http_server.ThreadingHTTPServer(("0.0.0.0", API_PORT), PolicyAPIHandler)
    srv.serve_forever()


class EnterpriseDLPGuard:
    def __init__(self):
        t = threading.Thread(target=start_policy_api, daemon=True)
        t.start()

    def request(self, flow: http.HTTPFlow) -> None:
        rules = load_rules()
        body_text = flow.request.get_text(strict=False) or ""
        header_blob = "\n".join(f"{k}: {v}" for k, v in flow.request.headers.items())
        inspect_blob = f"{flow.request.pretty_url}\n{header_blob}\n{body_text}"

        for rule in rules:
            if re.search(rule["pattern"], inspect_blob):
                append_log(
                    {
                        "ts": round(time.time(), 3),
                        "action": "BLOCK",
                        "rule": rule["id"],
                        "method": flow.request.method,
                        "host": flow.request.pretty_host,
                        "path": flow.request.path,
                        "client_ip": flow.client_conn.peername[0] if flow.client_conn.peername else "unknown",
                    }
                )
                flow.response = http.Response.make(
                    403,
                    json.dumps(
                        {
                            "blocked_by": "mitmproxy-dlp",
                            "rule": rule["id"],
                            "message": "Outbound secret exfiltration blocked inside TLS inspection gateway",
                        }
                    ).encode(),
                    {"Content-Type": "application/json", "X-DLP-Action": "BLOCK"},
                )
                return

        flow.request.headers["X-DLP-Inspected"] = "mitmproxy-12.3.2"
        append_log(
            {
                "ts": round(time.time(), 3),
                "action": "ALLOW",
                "rule": None,
                "method": flow.request.method,
                "host": flow.request.pretty_host,
                "path": flow.request.path,
                "client_ip": flow.client_conn.peername[0] if flow.client_conn.peername else "unknown",
            }
        )


addons = [EnterpriseDLPGuard()]
