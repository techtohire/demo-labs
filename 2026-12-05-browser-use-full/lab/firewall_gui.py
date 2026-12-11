#!/usr/bin/env python3
"""Synthetic EdgeGW-200 Firewall Admin Web GUI (127.0.0.1:18490) for browser-use lab."""
import http.server
import json
import socketserver
import threading
import time
import urllib.parse
from datetime import datetime, timezone

HOST = "127.0.0.1"
PORT = 18490

ADMIN_USER = "netadmin"
ADMIN_PASS = "LabFwPass2026!"
SESSION_TOKEN = "edgegw-lab-session-2026"

INITIAL_RULES = [
    {
        "id": "PF-101",
        "name": "HTTPS Web Proxy",
        "proto": "TCP",
        "wan_port": 443,
        "dest_ip": "192.0.2.20",
        "dest_port": 443,
        "source": "198.51.100.0/24",
        "risk": "LOW",
        "enabled": True,
    },
    {
        "id": "PF-102",
        "name": "Legacy SSH Bastion",
        "proto": "TCP",
        "wan_port": 22,
        "dest_ip": "192.0.2.50",
        "dest_port": 22,
        "source": "0.0.0.0/0",
        "risk": "CRITICAL (WAN SSH Open to Any)",
        "enabled": True,
    },
    {
        "id": "PF-103",
        "name": "WireGuard VPN",
        "proto": "UDP",
        "wan_port": 51820,
        "dest_ip": "192.0.2.30",
        "dest_port": 51820,
        "source": "203.0.113.0/24",
        "risk": "LOW",
        "enabled": True,
    },
]


class FirewallState:
    def __init__(self):
        self.lock = threading.Lock()
        self.reset()

    def reset(self):
        with self.lock:
            self.committed_rules = [dict(r) for r in INITIAL_RULES]
            self.staged_rules = [dict(r) for r in INITIAL_RULES]
            self.dirty = False
            self.revision = 1
            self.http_log = []
            self.audit_log = [
                {
                    "ts": datetime.now(timezone.utc).isoformat(),
                    "actor": "system",
                    "action": "init_config",
                    "detail": "Loaded baseline 3 port-forward rules (Revision 1)",
                }
            ]

    def log_http(self, method: str, path: str, status: int):
        with self.lock:
            self.http_log.append({"method": method, "path": path, "status": status})

    def toggle_rule(self, rule_id: str, enable: bool, actor: str = ADMIN_USER):
        with self.lock:
            for r in self.staged_rules:
                if r["id"] == rule_id:
                    r["enabled"] = enable
                    self.dirty = True
                    self.audit_log.append(
                        {
                            "ts": datetime.now(timezone.utc).isoformat(),
                            "actor": actor,
                            "action": "stage_change",
                            "rule_id": rule_id,
                            "enabled": enable,
                        }
                    )
                    return True
            return False

    def apply(self, actor: str = ADMIN_USER):
        with self.lock:
            self.committed_rules = [dict(r) for r in self.staged_rules]
            self.dirty = False
            self.revision += 1
            self.audit_log.append(
                {
                    "ts": datetime.now(timezone.utc).isoformat(),
                    "actor": actor,
                    "action": "save_and_apply",
                    "revision": self.revision,
                }
            )
            return self.revision

    def snapshot(self):
        with self.lock:
            return {
                "revision": self.revision,
                "dirty": self.dirty,
                "committed_rules": [dict(r) for r in self.committed_rules],
                "staged_rules": [dict(r) for r in self.staged_rules],
                "audit_log": list(self.audit_log),
                "http_log": list(self.http_log),
            }


STATE = FirewallState()

CSS = """
body { font-family: Segoe UI, Arial, sans-serif; background: #f8fafc; color: #0f172a; margin: 0; }
header { background: #1e3a8a; color: #fff; padding: 16px 28px; display: flex; justify-content: space-between; align-items: center; }
main { max-width: 1040px; margin: 28px auto; background: #fff; border: 1px solid #cbd5e1; border-radius: 10px; padding: 24px 28px; box-shadow: 0 4px 16px rgba(15,23,42,0.06); }
table { width: 100%; border-collapse: collapse; margin-top: 16px; }
th, td { border-bottom: 1px solid #e2e8f0; padding: 12px 10px; text-align: left; font-size: 14px; }
th { background: #f1f5f9; font-weight: 700; }
.badge-on { background: #dcfce7; color: #166534; padding: 4px 10px; border-radius: 999px; font-weight: 700; font-size: 12px; }
.badge-off { background: #e2e8f0; color: #475569; padding: 4px 10px; border-radius: 999px; font-weight: 700; font-size: 12px; }
.risk-high { color: #b91c1c; font-weight: 700; }
.btn { padding: 8px 14px; border-radius: 6px; border: none; cursor: pointer; font-weight: 600; font-size: 13px; }
.btn-danger { background: #dc2626; color: #fff; }
.btn-primary { background: #2563eb; color: #fff; }
.btn-secondary { background: #64748b; color: #fff; }
.banner-warn { background: #fffbeb; border: 1px solid #f59e0b; color: #92400e; padding: 12px 16px; border-radius: 8px; margin-bottom: 16px; display: flex; justify-content: space-between; align-items: center; }
.banner-ok { background: #f0fdf4; border: 1px solid #16a34a; color: #166534; padding: 12px 16px; border-radius: 8px; margin-bottom: 16px; }
input[type=text], input[type=password] { width: 100%; padding: 10px; border: 1px solid #cbd5e1; border-radius: 6px; margin: 6px 0 14px; box-sizing: border-box; }
"""


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        msg = fmt % args if args else fmt
        parts = msg.split()
        if len(parts) >= 3:
            STATE.log_http(parts[0].strip('"'), parts[1], int(parts[3]) if len(parts) > 3 and parts[3].isdigit() else 200)
        print(f"[EdgeGW] {msg}", flush=True)

    def _is_authed(self):
        cookie = self.headers.get("Cookie", "")
        return f"edgegw_session={SESSION_TOKEN}" in cookie

    def _send_html(self, body: str, status: int = 200, headers: dict | None = None):
        data = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        if headers:
            for k, v in headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def _send_json(self, obj: dict, status: int = 200):
        data = json.dumps(obj, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def _redirect(self, loc: str, headers: dict | None = None):
        self.send_response(302)
        self.send_header("Location", loc)
        if headers:
            for k, v in headers.items():
                self.send_header(k, v)
        self.end_headers()

    def do_GET(self):
        path = urllib.parse.urlparse(self.path).path
        if path == "/api/state":
            return self._send_json(STATE.snapshot())
        if path == "/login" or (path == "/" and not self._is_authed()):
            return self._send_html(
                f"""<!doctype html><html><head><title>EdgeGW-200 Firewall Login</title><style>{CSS}</style></head>
<body><header><strong>EdgeGW-200 Firewall Admin (Lab)</strong><span>127.0.0.1</span></header>
<main style="max-width:440px">
<h2>Administrator Sign In</h2>
<p>Synthetic RFC 5737 Firewall Lab — Authorized Loopback Testing Only.</p>
<form method="POST" action="/login">
  <label for="username">Username</label>
  <input id="username" name="username" type="text" placeholder="Enter username" required />
  <label for="password">Password</label>
  <input id="password" name="password" type="password" placeholder="Enter password" required />
  <button id="login-btn" class="btn btn-primary" type="submit">Sign In</button>
</form></main></body></html>"""
            )
        if not self._is_authed():
            return self._redirect("/login")

        snap = STATE.snapshot()
        banner = ""
        if snap["dirty"]:
            banner = (
                '<div class="banner-warn"><span><strong>Unsaved Changes Pending</strong> — Click Save &amp; Apply to commit rules to firewall dataplane.</span>'
                '<form method="POST" action="/apply" style="margin:0"><button id="save-apply-btn" class="btn btn-primary" type="submit">Save &amp; Apply</button></form></div>'
            )
        elif snap["revision"] > 1:
            banner = f'<div class="banner-ok"><strong>Configuration Applied (Revision {snap["revision"]})</strong> — All staged port-forwarding changes are live.</div>'

        rows = []
        for r in snap["staged_rules"]:
            st_badge = '<span class="badge-on">ENABLED</span>' if r["enabled"] else '<span class="badge-off">DISABLED</span>'
            risk_cls = "risk-high" if "CRITICAL" in r["risk"] else ""
            if r["enabled"]:
                action_btn = (
                    f'<form method="POST" action="/rule/{r["id"]}/disable" style="margin:0">'
                    f'<button id="disable-{r["id"]}" class="btn btn-danger" type="submit">Disable {r["id"]}</button></form>'
                )
            else:
                action_btn = (
                    f'<form method="POST" action="/rule/{r["id"]}/enable" style="margin:0">'
                    f'<button id="enable-{r["id"]}" class="btn btn-secondary" type="submit">Enable {r["id"]}</button></form>'
                )
            rows.append(
                f"<tr><td><strong>{r['id']}</strong></td><td>{r['name']}</td><td>{r['proto']} {r['wan_port']}</td>"
                f"<td>{r['dest_ip']}:{r['dest_port']}</td><td>{r['source']}</td>"
                f'<td class="{risk_cls}">{r["risk"]}</td><td>{st_badge}</td><td>{action_btn}</td></tr>'
            )

        return self._send_html(
            f"""<!doctype html><html><head><title>EdgeGW-200 Port Forwarding</title><style>{CSS}</style></head>
<body><header><strong>EdgeGW-200 Firewall Admin (Lab)</strong><span>Revision {snap['revision']}  |  User: {ADMIN_USER}</span></header>
<main>
<h2>NAT / Port Forwarding Rules</h2>
<p>Review WAN-to-LAN port-forward rules. Disable any rule exposing SSH (port 22) to 0.0.0.0/0 and click Save &amp; Apply.</p>
{banner}
<table>
<thead><tr><th>Rule ID</th><th>Description</th><th>WAN Port</th><th>Destination</th><th>Allowed Source</th><th>Risk Assessment</th><th>Status</th><th>Action</th></tr></thead>
<tbody>{''.join(rows)}</tbody>
</table>
</main></body></html>"""
        )

    def do_POST(self):
        path = urllib.parse.urlparse(self.path).path
        length = int(self.headers.get("Content-Length", "0") or "0")
        raw = self.rfile.read(length).decode("utf-8", errors="replace")
        form = urllib.parse.parse_qs(raw)

        if path == "/api/reset":
            STATE.reset()
            return self._send_json({"ok": True, "revision": STATE.revision})

        if path == "/login":
            u = (form.get("username") or [""])[0]
            p = (form.get("password") or [""])[0]
            if u == ADMIN_USER and p == ADMIN_PASS:
                return self._redirect("/port-forward", {"Set-Cookie": f"edgegw_session={SESSION_TOKEN}; Path=/; HttpOnly"})
            return self._send_html("<h3>Invalid credentials</h3><a href='/login'>Back</a>", status=401)

        if not self._is_authed():
            return self._redirect("/login")

        if path.startswith("/rule/") and path.endswith("/disable"):
            rid = path.split("/")[2]
            STATE.toggle_rule(rid, False)
            return self._redirect("/port-forward")
        if path.startswith("/rule/") and path.endswith("/enable"):
            rid = path.split("/")[2]
            STATE.toggle_rule(rid, True)
            return self._redirect("/port-forward")
        if path == "/apply":
            STATE.apply()
            return self._redirect("/port-forward")
        return self._send_json({"error": "not found"}, status=404)


def start_server():
    socketserver.TCPServer.allow_reuse_address = True
    httpd = socketserver.TCPServer((HOST, PORT), Handler)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    return httpd


if __name__ == "__main__":
    srv = start_server()
    print(f"EdgeGW-200 Lab GUI listening on http://{HOST}:{PORT}")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        srv.shutdown()
