#!/usr/bin/env python3
"""Mock branch-firewall web GUI (LAB-FW1). 100% synthetic, loopback only.
Light theme. Lab creds only. RFC5737 documentation IPs + synthetic MACs.
NOT a real device and NOT connected to anything."""
import http.cookies
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs

USER, PW = "labadmin", "Lab-Admin-123"
SESSION = "lab-session-ok"

IFACES = [
    ("ge-0/0/0", "up",   "192.0.2.1/30",     "1000", "UPLINK to core",      "full"),
    ("ge-0/0/1", "up",   "198.51.100.1/24",  "1000", "LAN users (VLAN 20)", "full"),
    ("ge-0/0/2", "up",   "203.0.113.1/29",   "1000", "DMZ servers",         "full"),
    ("ge-0/0/3", "down",  "-",               "1000", "spare",               "-"),
    ("ge-0/0/4", "admin-down", "-",          "1000", "disabled port",       "-"),
    ("lo0",      "up",   "198.51.100.254/32","-",    "loopback / router-id","-"),
]
ARP = [
    ("198.51.100.10", "52:54:00:ab:cd:01", "ge-0/0/1", "0:03:12"),
    ("198.51.100.11", "52:54:00:ab:cd:02", "ge-0/0/1", "0:00:47"),
    ("198.51.100.12", "52:54:00:ab:cd:03", "ge-0/0/1", "1:22:05"),
    ("203.0.113.2",   "52:54:00:ab:cd:10", "ge-0/0/2", "0:09:58"),
    ("203.0.113.3",   "52:54:00:ab:cd:11", "ge-0/0/2", "2:41:30"),
    ("192.0.2.2",     "52:54:00:ab:cd:20", "ge-0/0/0", "0:00:05"),
]

CSS = """
<style>
 :root{color-scheme:light}
 *{box-sizing:border-box;font-family:'Segoe UI',Arial,sans-serif}
 body{margin:0;background:#f4f6f9;color:#1f2733}
 .top{background:#1e4e8c;color:#fff;padding:14px 26px;font-size:20px;font-weight:600;letter-spacing:.3px}
 .top small{font-weight:400;opacity:.8;font-size:13px;margin-left:10px}
 .nav{background:#fff;border-bottom:1px solid #dde3ea;padding:0 26px}
 .nav a{display:inline-block;padding:13px 18px;color:#1e4e8c;text-decoration:none;font-size:15px}
 .nav a:hover{background:#eef3f9}
 .wrap{max-width:1000px;margin:26px auto;padding:0 22px}
 h2{color:#1e3a5f;font-size:22px;margin:6px 0 16px}
 table{width:100%;border-collapse:collapse;background:#fff;border:1px solid #dde3ea;border-radius:8px;overflow:hidden}
 th{background:#eef3f9;color:#2c3e55;text-align:left;padding:11px 14px;font-size:14px;border-bottom:1px solid #dde3ea}
 td{padding:10px 14px;font-size:14px;border-bottom:1px solid #eef1f5}
 tr:last-child td{border-bottom:none}
 .up{color:#1b8a4b;font-weight:600}.down{color:#b23b3b;font-weight:600}.adm{color:#9a6b00;font-weight:600}
 .card{background:#fff;border:1px solid #dde3ea;border-radius:10px;padding:26px;max-width:380px;margin:70px auto;box-shadow:0 2px 10px rgba(30,78,140,.08)}
 .card h2{text-align:center}
 label{display:block;font-size:13px;color:#51606f;margin:14px 0 5px}
 input{width:100%;padding:10px 12px;border:1px solid #c6d0dc;border-radius:6px;font-size:15px}
 button{margin-top:20px;width:100%;background:#1e4e8c;color:#fff;border:none;padding:11px;border-radius:6px;font-size:15px;cursor:pointer}
 .hint{font-size:12px;color:#8a98a8;text-align:center;margin-top:14px}
 .dash{display:flex;gap:16px;flex-wrap:wrap}
 .tile{background:#fff;border:1px solid #dde3ea;border-radius:10px;padding:18px 22px;flex:1;min-width:200px}
 .tile .n{font-size:30px;font-weight:700;color:#1e4e8c}.tile .l{font-size:13px;color:#6b7889;margin-top:4px}
</style>
"""

def page(body, nav=True):
    n = ""
    if nav:
        n = ('<div class="nav"><a href="/dashboard">Dashboard</a>'
             '<a href="/interfaces">Interfaces</a><a href="/arp">ARP Table</a>'
             '<a href="/logout">Log out</a></div>')
    return (f"<!doctype html><html><head><meta charset='utf-8'><title>LAB-FW1</title>{CSS}</head>"
            f"<body><div class='top'>LAB-FW1 <small>Branch Firewall &middot; Lab Appliance (synthetic)</small></div>"
            f"{n}<div class='wrap'>{body}</div></body></html>")

class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        import sys; sys.stderr.write("GUI " + (a[0] % a[1:]) + "\n")
    def _auth(self):
        c = http.cookies.SimpleCookie(self.headers.get("Cookie", ""))
        return c.get("sid") and c["sid"].value == SESSION
    def _html(self, body, nav=True, code=200, cookie=None):
        h = page(body, nav).encode()
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        if cookie: self.send_header("Set-Cookie", cookie)
        self.send_header("Content-Length", str(len(h)))
        self.end_headers(); self.wfile.write(h)
    def _redir(self, loc, cookie=None):
        self.send_response(303); self.send_header("Location", loc)
        if cookie: self.send_header("Set-Cookie", cookie)
        self.end_headers()
    def do_GET(self):
        p = self.path.split("?")[0]
        if p in ("/", "/login"):
            return self._html("<div class='card'><h2>Sign in</h2>"
                "<form method='POST' action='/login'>"
                "<label>Username</label><input name='username' autocomplete='off'>"
                "<label>Password</label><input name='password' type='password'>"
                "<button type='submit'>Log in</button></form>"
                "<div class='hint'>Lab appliance &middot; authorized lab use only</div></div>", nav=False)
        if p == "/logout":
            return self._redir("/login", cookie="sid=; Max-Age=0; Path=/")
        if not self._auth():
            return self._redir("/login")
        if p == "/dashboard":
            up = sum(1 for i in IFACES if i[1] == "up")
            return self._html(f"<h2>Dashboard</h2><div class='dash'>"
                f"<div class='tile'><div class='n'>{len(IFACES)}</div><div class='l'>Interfaces</div></div>"
                f"<div class='tile'><div class='n'>{up}</div><div class='l'>Interfaces up</div></div>"
                f"<div class='tile'><div class='n'>{len(ARP)}</div><div class='l'>ARP entries</div></div>"
                f"</div><p style='color:#6b7889;margin-top:22px'>Use the tabs above to view the "
                f"interface table and the ARP table.</p>")
        if p == "/interfaces":
            rows = ""
            for name, st, ip, sp, desc, dup in IFACES:
                cls = {"up": "up", "down": "down", "admin-down": "adm"}.get(st, "")
                rows += (f"<tr><td>{name}</td><td class='{cls}'>{st}</td><td>{ip}</td>"
                         f"<td>{sp}</td><td>{dup}</td><td>{desc}</td></tr>")
            return self._html("<h2>Interface Table</h2><table><tr><th>Interface</th><th>Status</th>"
                "<th>IP Address</th><th>Speed (Mbps)</th><th>Duplex</th><th>Description</th></tr>"
                f"{rows}</table>")
        if p == "/arp":
            rows = "".join(f"<tr><td>{ip}</td><td>{mac}</td><td>{ifc}</td><td>{age}</td></tr>"
                           for ip, mac, ifc, age in ARP)
            return self._html("<h2>ARP Table</h2><table><tr><th>IP Address</th><th>MAC Address</th>"
                f"<th>Interface</th><th>Age</th></tr>{rows}</table>")
        self._html("<h2>404</h2><p>Not found.</p>", code=404)
    def do_POST(self):
        if self.path.split("?")[0] == "/login":
            n = int(self.headers.get("Content-Length", 0))
            d = parse_qs(self.rfile.read(n).decode())
            if d.get("username", [""])[0] == USER and d.get("password", [""])[0] == PW:
                return self._redir("/dashboard", cookie=f"sid={SESSION}; Path=/")
            return self._html("<div class='card'><h2>Sign in</h2>"
                "<p style='color:#b23b3b;text-align:center'>Invalid lab credentials.</p>"
                "<form method='POST' action='/login'>"
                "<label>Username</label><input name='username'>"
                "<label>Password</label><input name='password' type='password'>"
                "<button type='submit'>Log in</button></form></div>", nav=False, code=401)
        self._html("<h2>404</h2>", code=404)

if __name__ == "__main__":
    import sys
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8099
    print(f"mock GUI (LAB-FW1) on 127.0.0.1:{port}", file=sys.stderr)
    ThreadingHTTPServer(("127.0.0.1", port), H).serve_forever()
