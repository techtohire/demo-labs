#!/usr/bin/env python3
"""Mock SOHO router/firewall admin console 'NetEdge R200' on loopback (127.0.0.1).
Stateful: disabling a port-forward rule really flips its state server-side so the
agent's action can be verified. 100% synthetic; RFC5737 doc IPs only. Lab only."""
import http.server, socketserver, urllib.parse, json, sys

USER, PW = "admin", "Edge-Admin-2026"
COOKIE = "edgesess=ok-lab-session"

# Port-forward (NAT) rules. Rule #3 exposes RDP (TCP 3389) to the WAN - the target.
RULES = [
  {"id":"pf1","name":"Web-HTTP","wan":80,"lan_ip":"192.0.2.10","lan_port":80,"proto":"TCP","enabled":True},
  {"id":"pf2","name":"Web-HTTPS","wan":443,"lan_ip":"192.0.2.10","lan_port":443,"proto":"TCP","enabled":True},
  {"id":"pf3","name":"RDP-Access","wan":3389,"lan_ip":"192.0.2.25","lan_port":3389,"proto":"TCP","enabled":True},
  {"id":"pf4","name":"Game-UDP","wan":27015,"lan_ip":"192.0.2.40","lan_port":27015,"proto":"UDP","enabled":True},
  {"id":"pf5","name":"VoIP-SIP","wan":5060,"lan_ip":"192.0.2.50","lan_port":5060,"proto":"UDP","enabled":True},
]

CSS = """<style>
body{font-family:'Segoe UI',Arial,sans-serif;background:#f4f6fa;color:#1b2430;margin:0}
.top{background:#1f6fb2;color:#fff;padding:14px 26px;font-size:20px;font-weight:600}
.top small{font-weight:400;opacity:.85;font-size:13px;margin-left:10px}
.nav{background:#e8eef5;padding:10px 26px;border-bottom:1px solid #d3dde8}
.nav a{color:#1f6fb2;text-decoration:none;margin-right:22px;font-weight:600;font-size:15px}
.wrap{padding:26px;max-width:960px}
h2{margin:0 0 16px;font-size:22px}
table{border-collapse:collapse;width:100%;background:#fff;box-shadow:0 1px 3px rgba(0,0,0,.08)}
th,td{padding:11px 14px;text-align:left;border-bottom:1px solid #e4eaf1;font-size:15px}
th{background:#f0f4f9;color:#44546a;font-size:13px;text-transform:uppercase;letter-spacing:.4px}
.badge-on{background:#e3f6e8;color:#1c7a3a;padding:3px 10px;border-radius:12px;font-size:13px;font-weight:600}
.badge-off{background:#f2e3e3;color:#a12a2a;padding:3px 10px;border-radius:12px;font-size:13px;font-weight:600}
button{background:#1f6fb2;color:#fff;border:0;padding:7px 14px;border-radius:5px;font-size:14px;cursor:pointer}
button.off{background:#c0392b}
.card{background:#fff;padding:20px;border-radius:8px;box-shadow:0 1px 3px rgba(0,0,0,.08);margin-bottom:16px}
input{padding:9px;font-size:15px;border:1px solid #c3cedb;border-radius:5px;width:240px}
label{display:block;margin:10px 0 4px;font-weight:600;font-size:14px}
.note{color:#6b7684;font-size:13px;margin-top:8px}
</style>"""

def page(body, nav=True):
    n = ('<div class="nav"><a href="/dashboard">Dashboard</a>'
         '<a href="/portforward">Port Forwarding</a>'
         '<a href="/firewall">Firewall</a></div>') if nav else ""
    return ("<!doctype html><html><head><meta charset=utf-8><title>NetEdge R200 Admin</title>"
            +CSS+"</head><body>"
            '<div class="top">NetEdge R200 <small>Router / Firewall Admin Console &mdash; LAB-EDGE-1 (lab, loopback only)</small></div>'
            +n+'<div class="wrap">'+body+'</div></body></html>')

def login_page(err=""):
    e = f'<p style="color:#c0392b">{err}</p>' if err else ""
    return page('<div class="card" style="max-width:340px">'
        '<h2>Sign in</h2>'+e+
        '<form method="POST" action="/login">'
        '<label for="username">Username</label><input id="username" name="username" autocomplete="off">'
        '<label for="password">Password</label><input id="password" name="password" type="password">'
        '<div style="margin-top:16px"><button type="submit" id="login">Log in</button></div>'
        '</form><p class="note">Authorized lab administrators only.</p></div>', nav=False)

def dashboard():
    on = sum(1 for r in RULES if r["enabled"])
    return page('<h2>Dashboard</h2>'
        '<div class="card"><b>Device:</b> NetEdge R200 &nbsp; <b>Role:</b> Edge router / firewall &nbsp; '
        '<b>Firmware:</b> 2.4.1-lab</div>'
        f'<div class="card"><b>Port-forwarding rules:</b> {len(RULES)} configured, {on} enabled.<br>'
        'Use the <b>Port Forwarding</b> tab to review and manage inbound NAT rules.</div>')

def portforward(msg=""):
    rows=""
    for r in RULES:
        badge = ('<span class="badge-on">Enabled</span>' if r["enabled"]
                 else '<span class="badge-off">Disabled</span>')
        btn = ('off">Disable' if r["enabled"] else '">Enable')
        rows += (f'<tr><td>{r["name"]}</td><td>{r["wan"]}</td>'
                 f'<td>{r["lan_ip"]}:{r["lan_port"]}</td><td>{r["proto"]}</td><td>{badge}</td>'
                 f'<td><form method="POST" action="/portforward/toggle" style="margin:0">'
                 f'<input type="hidden" name="id" value="{r["id"]}">'
                 f'<button id="toggle-{r["id"]}" name="go" value="1" class="{btn}</button></form></td></tr>')
    m = f'<div class="card" style="background:#eef6ff">{msg}</div>' if msg else ""
    return page('<h2>Port Forwarding (inbound NAT)</h2>'+m+
        '<table><tr><th>Rule</th><th>WAN Port</th><th>Forward To</th><th>Protocol</th>'
        '<th>Status</th><th>Action</th></tr>'+rows+'</table>'
        '<p class="note">Each rule forwards an inbound WAN port to an internal host. '
        'Disabling a rule stops that inbound forward.</p>')

def firewall():
    return page('<h2>Firewall</h2><div class="card">Default inbound policy: '
        '<b>deny</b>. Inbound access is permitted only by the port-forwarding rules above.</div>')

class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _auth(self):
        return COOKIE in (self.headers.get("Cookie") or "")
    def _send(self, html, code=200, cookie=None, redirect=None):
        self.send_response(code)
        if redirect: self.send_header("Location", redirect)
        if cookie: self.send_header("Set-Cookie", cookie+"; Path=/")
        self.send_header("Content-Type","text/html; charset=utf-8")
        body=html.encode() if html else b""
        self.send_header("Content-Length",str(len(body)))
        self.end_headers()
        if body: self.wfile.write(body)
    def do_GET(self):
        p=urllib.parse.urlparse(self.path).path
        if p in ("/","" ):
            return self._send("", 302, redirect="/dashboard" if self._auth() else "/login")
        if p=="/login": return self._send(login_page())
        if not self._auth(): return self._send("", 302, redirect="/login")
        if p=="/dashboard": return self._send(dashboard())
        if p=="/portforward": return self._send(portforward())
        if p=="/firewall": return self._send(firewall())
        return self._send(page("<h2>404</h2>"),404)
    def do_POST(self):
        p=urllib.parse.urlparse(self.path).path
        ln=int(self.headers.get("Content-Length","0") or 0)
        data=urllib.parse.parse_qs(self.rfile.read(ln).decode())
        if p=="/login":
            if data.get("username",[""])[0]==USER and data.get("password",[""])[0]==PW:
                return self._send("",302,cookie=COOKIE,redirect="/dashboard")
            return self._send(login_page("Invalid credentials."))
        if not self._auth(): return self._send("",302,redirect="/login")
        if p=="/portforward/toggle":
            rid=data.get("id",[""])[0]
            for r in RULES:
                if r["id"]==rid:
                    r["enabled"]=not r["enabled"]
                    st="disabled" if not r["enabled"] else "enabled"
                    return self._send("",302,redirect="/portforward")
            return self._send("",302,redirect="/portforward")
        return self._send("",404)

if __name__=="__main__":
    port=int(sys.argv[1]) if len(sys.argv)>1 else 8099
    socketserver.ThreadingTCPServer.allow_reuse_address = True
    socketserver.ThreadingTCPServer.daemon_threads = True
    with socketserver.ThreadingTCPServer(("127.0.0.1",port),H) as s:
        print(f"lab server on 127.0.0.1:{port}",flush=True)
        s.serve_forever()
