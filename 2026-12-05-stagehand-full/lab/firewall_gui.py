"""Synthetic self-owned Loopback Firewall GUI (NetGate-FW 400) on 127.0.0.1:18560.

Provides a clean login form + authenticated dashboard displaying NAT Port-Forwarding
and Firewall Filter tables for the Stagehand 4.5.0 browser-agent CSV export lab.
Zero external network access; strictly bound to 127.0.0.1:18560.
"""
import http.cookies
import http.server
import secrets
import urllib.parse

HOST = "127.0.0.1"
PORT = 18560
VALID_USER = "netops_admin"
VALID_PASS = "LabFW-Audit-2026!"
SESSIONS: set[str] = set()

NAT_RULES = [
    {"id": "NAT-101", "interface": "wan0", "proto": "TCP", "ext_port": "443", "int_dest": "192.0.2.10:443", "source": "0.0.0.0/0", "status": "enabled", "comment": "Public HTTPS ingress"},
    {"id": "NAT-102", "interface": "wan0", "proto": "TCP", "ext_port": "22", "int_dest": "192.0.2.20:22", "source": "0.0.0.0/0", "status": "enabled", "comment": "AUDIT RISK: World-open WAN SSH"},
    {"id": "NAT-103", "interface": "wan0", "proto": "UDP", "ext_port": "51820", "int_dest": "192.0.2.30:51820", "source": "198.51.100.0/24", "status": "enabled", "comment": "Site-to-site WireGuard"},
    {"id": "NAT-104", "interface": "wan0", "proto": "TCP", "ext_port": "8443", "int_dest": "192.0.2.40:8443", "source": "203.0.113.0/24", "status": "disabled", "comment": "Staging admin portal"},
]

FW_RULES = [
    {"id": "FW-201", "zone": "WAN-to-DMZ", "action": "ALLOW", "proto": "TCP", "dst_port": "443", "src_cidr": "0.0.0.0/0", "dst_cidr": "192.0.2.10/32", "log": "yes"},
    {"id": "FW-202", "zone": "OOB-MGMT", "action": "ALLOW", "proto": "TCP", "dst_port": "179", "src_cidr": "198.51.100.2/32", "dst_cidr": "198.51.100.1/32", "log": "yes"},
    {"id": "FW-203", "zone": "OOB-MGMT", "action": "ALLOW", "proto": "TCP", "dst_port": "23", "src_cidr": "198.51.100.0/24", "dst_cidr": "192.0.2.0/24", "log": "no"},
    {"id": "FW-204", "zone": "LAN-to-WAN", "action": "DENY", "proto": "ANY", "dst_port": "ANY", "src_cidr": "192.0.2.0/24", "dst_cidr": "203.0.113.77/32", "log": "yes"},
    {"id": "FW-205", "zone": "DEFAULT", "action": "DENY", "proto": "ANY", "dst_port": "ANY", "src_cidr": "0.0.0.0/0", "dst_cidr": "0.0.0.0/0", "log": "yes"},
]

LOGIN_HTML = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>NetGate-FW 400 Login</title>
<style>body{font-family:sans-serif;background:#f8fafc;color:#0f172a;padding:40px;}
.card{max-width:420px;margin:40px auto;background:#fff;border:1px solid #cbd5e1;border-radius:10px;padding:28px;}
input{width:100%;padding:10px;margin:8px 0 16px;border:1px solid #94a3b8;border-radius:6px;box-sizing:border-box;}
button{background:#2563eb;color:#fff;border:0;padding:10px 18px;border-radius:6px;cursor:pointer;font-weight:600;}</style></head>
<body><div class="card">
<h1>NetGate-FW 400</h1>
<p>Synthetic Loopback Firewall Management GUI</p>
<form method="POST" action="/login">
  <label for="username">Username</label>
  <input id="username" name="username" type="text" placeholder="Enter username" required />
  <label for="password">Password</label>
  <input id="password" name="password" type="password" placeholder="Enter password" required />
  <button id="login-btn" type="submit">Sign In</button>
</form>
</div></body></html>"""


def render_dashboard() -> str:
    nat_rows = "".join(
        f"<tr><td>{r['id']}</td><td>{r['interface']}</td><td>{r['proto']}</td><td>{r['ext_port']}</td>"
        f"<td>{r['int_dest']}</td><td>{r['source']}</td><td>{r['status']}</td><td>{r['comment']}</td></tr>"
        for r in NAT_RULES
    )
    fw_rows = "".join(
        f"<tr><td>{r['id']}</td><td>{r['zone']}</td><td>{r['action']}</td><td>{r['proto']}</td>"
        f"<td>{r['dst_port']}</td><td>{r['src_cidr']}</td><td>{r['dst_cidr']}</td><td>{r['log']}</td></tr>"
        for r in FW_RULES
    )
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>NetGate-FW 400 Policy Dashboard</title>
<style>body{{font-family:sans-serif;background:#f8fafc;color:#0f172a;padding:28px;}}
table{{border-collapse:collapse;width:100%;background:#fff;margin:14px 0 28px;}}
th,td{{border:1px solid #cbd5e1;padding:8px 10px;text-align:left;font-size:14px;}}
th{{background:#eff6ff;color:#1e3a8a;}}</style></head>
<body>
<h1>NetGate-FW 400 — Authenticated Policy Dashboard</h1>
<p id="auth-status">Signed in as <strong>netops_admin</strong> (Read-Only Audit Session)</p>
<h2>NAT Port-Forwarding Table</h2>
<table id="nat-table">
  <thead><tr><th>ID</th><th>Interface</th><th>Proto</th><th>Ext Port</th><th>Internal Dest</th><th>Source</th><th>Status</th><th>Comment</th></tr></thead>
  <tbody>{nat_rows}</tbody>
</table>
<h2>Firewall Filter Rules</h2>
<table id="fw-table">
  <thead><tr><th>ID</th><th>Zone</th><th>Action</th><th>Proto</th><th>Dst Port</th><th>Source CIDR</th><th>Dest CIDR</th><th>Log</th></tr></thead>
  <tbody>{fw_rows}</tbody>
</table>
</body></html>"""


class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        return

    def _is_authed(self) -> bool:
        raw = self.headers.get("Cookie", "")
        c = http.cookies.SimpleCookie()
        c.load(raw)
        return "fw_session" in c and c["fw_session"].value in SESSIONS

    def do_GET(self):
        if self.path in ("/", "/login"):
            body = LOGIN_HTML.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        elif self.path == "/dashboard":
            if not self._is_authed():
                self.send_response(302)
                self.send_header("Location", "/login")
                self.end_headers()
                return
            body = render_dashboard().encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            self.send_response(404)
            self.end_headers()

    def do_POST(self):
        if self.path == "/login":
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length).decode("utf-8", errors="replace")
            params = urllib.parse.parse_qs(raw)
            user = params.get("username", [""])[0]
            pw = params.get("password", [""])[0]
            if user == VALID_USER and pw == VALID_PASS:
                tok = secrets.token_hex(16)
                SESSIONS.add(tok)
                self.send_response(302)
                self.send_header("Set-Cookie", f"fw_session={tok}; HttpOnly; Path=/")
                self.send_header("Location", "/dashboard")
                self.end_headers()
                return
            self.send_response(401)
            self.end_headers()
            self.wfile.write(b"Invalid credentials")
        else:
            self.send_response(404)
            self.end_headers()


if __name__ == "__main__":
    srv = http.server.ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"NetGate-FW 400 listening on http://{HOST}:{PORT}", flush=True)
    srv.serve_forever()
