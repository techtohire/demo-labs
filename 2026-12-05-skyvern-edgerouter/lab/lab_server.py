#!/usr/bin/env python3
# Mock "EdgeRouter ER-LAB" web admin console. 100% SYNTHETIC lab, loopback only.
# Doc IPs only (RFC5737). Fake creds. No real device is touched.
import json, os, re, html, http.cookies, threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

HERE = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(HERE, "state.json")
SEED  = os.path.join(HERE, "seed_state.json")
USER, PW = "labadmin", "Lab-Admin-123"
SESSION = "er-lab-ok"
LOCK = threading.Lock()

def load():
    with open(STATE) as f: return json.load(f)
def save(s):
    tmp = STATE + ".tmp"
    with open(tmp, "w") as f: json.dump(s, f, indent=2)
    os.replace(tmp, STATE)

CSS = """
<style>
 body{font-family:-apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;background:#f5f7fa;color:#1f2933;margin:0}
 .top{background:#2563eb;color:#fff;padding:12px 20px;font-size:18px;font-weight:600;display:flex;justify-content:space-between}
 .top .env{background:#fde68a;color:#78350f;font-size:12px;padding:3px 8px;border-radius:4px;font-weight:600}
 .nav{background:#fff;border-bottom:1px solid #e4e7eb;padding:0 20px}
 .nav a{display:inline-block;padding:12px 16px;color:#334e68;text-decoration:none;font-size:14px}
 .nav a.active{color:#2563eb;border-bottom:3px solid #2563eb;font-weight:600}
 .wrap{max-width:900px;margin:24px auto;padding:0 20px}
 .card{background:#fff;border:1px solid #e4e7eb;border-radius:8px;padding:20px;margin-bottom:18px}
 h2{margin:0 0 14px;font-size:17px;color:#243b53}
 table{width:100%;border-collapse:collapse;font-size:14px}
 th,td{text-align:left;padding:9px 10px;border-bottom:1px solid #eef1f5}
 th{color:#627d98;font-size:12px;text-transform:uppercase;letter-spacing:.04em}
 .pill{font-size:12px;padding:2px 8px;border-radius:10px;font-weight:600}
 .up{background:#def7ec;color:#03543f}.down{background:#fde8e8;color:#9b1c1c}
 label{display:block;font-size:13px;color:#486581;margin:10px 0 4px}
 input,select{padding:8px 10px;border:1px solid #cbd2d9;border-radius:6px;font-size:14px;min-width:220px}
 button,.btn{background:#2563eb;color:#fff;border:0;padding:9px 16px;border-radius:6px;font-size:14px;cursor:pointer}
 .btn.sec{background:#e4e7eb;color:#243b53}
 .btn.warn{background:#b91c1c}
 .err{background:#fde8e8;color:#9b1c1c;border:1px solid #f8b4b4;padding:10px 12px;border-radius:6px;margin:10px 0;font-size:14px}
 .ok{background:#def7ec;color:#03543f;border:1px solid #84e1bc;padding:10px 12px;border-radius:6px;margin:10px 0;font-size:14px}
 .dirty{background:#fef3c7;color:#92400e;border:1px solid #fcd34d;padding:8px 12px;border-radius:6px;margin:10px 0;font-size:13px}
 .hint{color:#829ab1;font-size:12px}
</style>"""

def page(title, body, active, s):
    nav = ""
    for href,label in [("/dashboard","Status"),("/interfaces","Interfaces"),("/firewall","Firewall"),("/dhcp","DHCP")]:
        cls = "active" if href==active else ""
        nav += f'<a class="{cls}" href="{href}">{label}</a>'
    dirty = '<div class="dirty">You have unsaved changes. Click <b>Save &amp; Apply</b> to activate them.</div>' if s.get("dirty") else ""
    applybar = '<form method="POST" action="/apply" style="margin:10px 0"><button type="submit">Save &amp; Apply</button></form>' if active!="/dashboard" else ""
    return f"""<!doctype html><html><head><meta charset=utf-8><title>{title}</title>{CSS}</head><body>
<div class="top"><span>EdgeRouter ER-LAB &nbsp; admin console</span><span class="env">SYNTHETIC LAB &middot; loopback &middot; doc IPs only</span></div>
<div class="nav">{nav}</div><div class="wrap">{dirty}{body}{applybar}</div></body></html>"""

LOGIN = f"""<!doctype html><html><head><meta charset=utf-8><title>EdgeRouter ER-LAB login</title>{CSS}</head><body>
<div class="top"><span>EdgeRouter ER-LAB</span><span class="env">SYNTHETIC LAB</span></div>
<div class="wrap"><div class="card" style="max-width:360px;margin:60px auto">
<h2>Sign in</h2>{{err}}
<form method="POST" action="/login">
<label>Username</label><input name="username" autocomplete="off">
<label>Password</label><input name="password" type="password" autocomplete="off">
<div style="margin-top:16px"><button type="submit">Log in</button></div>
<div class="hint" style="margin-top:12px">Lab credentials are fake and for this offline demo only.</div>
</form></div></div></body></html>"""

CIDR = re.compile(r"^(\d{1,3}\.){3}\d{1,3}/\d{1,2}$")

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def _authed(self):
        c = http.cookies.SimpleCookie(self.headers.get("Cookie",""))
        return c.get("sess") and c["sess"].value == SESSION
    def _send(self, body, code=200, ctype="text/html", cookie=None):
        b = body.encode()
        self.send_response(code); self.send_header("Content-Type",ctype)
        self.send_header("Content-Length",str(len(b)))
        if cookie: self.send_header("Set-Cookie",cookie)
        self.end_headers(); self.wfile.write(b)
    def _redirect(self, to, cookie=None):
        self.send_response(303); self.send_header("Location",to)
        if cookie: self.send_header("Set-Cookie",cookie)
        self.end_headers()
    def _body(self):
        n=int(self.headers.get("Content-Length",0)); return parse_qs(self.rfile.read(n).decode())

    def do_GET(self):
        p=urlparse(self.path).path
        if p=="/": return self._redirect("/dashboard")
        if p=="/login": return self._send(LOGIN.replace("{err}",""))
        if p=="/healthz": return self._send("ok",ctype="text/plain")
        if not self._authed(): return self._redirect("/login")
        s=load()
        if p=="/dashboard": return self._send(self.dashboard(s))
        if p=="/interfaces": return self._send(self.interfaces(s))
        if p=="/firewall": return self._send(self.firewall(s))
        if p=="/dhcp": return self._send(self.dhcp(s))
        return self._send("<h1>404</h1>",404)

    def do_POST(self):
        p=urlparse(self.path).path
        if p=="/login":
            b=self._body()
            if b.get("username",[""])[0]==USER and b.get("password",[""])[0]==PW:
                return self._redirect("/dashboard", cookie=f"sess={SESSION}; Path=/")
            return self._send(LOGIN.replace("{err}",'<div class="err">Invalid username or password.</div>'),401)
        if not self._authed(): return self._redirect("/login")
        with LOCK:
            s=load()
            if p=="/iface-toggle":
                b=self._body(); name=b.get("name",[""])[0]
                for i in s["interfaces"]:
                    if i["name"]==name:
                        i["enabled"]=not i["enabled"]; i["status"]="up" if i["enabled"] else "admin-down"
                s["dirty"]=True; save(s); return self._redirect("/interfaces")
            if p=="/dhcp-toggle":
                b=self._body(); sub=b.get("subnet",[""])[0]
                for dd in s["dhcp"]:
                    if dd["subnet"]==sub: dd["enabled"]=not dd["enabled"]
                s["dirty"]=True; save(s); return self._redirect("/dhcp")
            if p=="/firewall-add":
                b={k:v[0].strip() for k,v in self._body().items()}
                err=self.validate_fw(b,s)
                if err: return self._send(self.firewall(s,err=err,form=b),400)
                s["firewall"].append({"name":b["name"],"action":b["action"],"proto":b["proto"],
                                      "src":b["src"],"dst":b["dst"],"dport":b["dport"]})
                s["dirty"]=True; save(s); return self._redirect("/firewall")
            if p=="/apply":
                s["applied"]=True; s["dirty"]=False; save(s); return self._redirect("/dashboard")
        return self._send("<h1>404</h1>",404)

    def validate_fw(self,b,s):
        if not b.get("name"): return "Rule name is required."
        if b.get("action","") not in ("accept","drop","reject"): return "Action is required (accept, drop or reject)."
        if not CIDR.match(b.get("src","")): return "Source must be in CIDR notation, e.g. 198.51.100.0/24."
        dst=b.get("dst","")
        if dst not in s["aliases"]:
            return ("Unknown destination '%s'. Destination must be a defined address alias. Defined aliases: %s."
                    % (html.escape(dst), ", ".join(s["aliases"].keys())))
        if not re.match(r"^\d{1,5}$", b.get("dport","")): return "Destination port must be a number, e.g. 443."
        return None

    def dashboard(self,s):
        rows="".join(f'<tr><td>{i["name"]}</td><td>{i["role"]}</td><td>{i["ip"]}</td>'
            f'<td><span class="pill {"up" if i["status"]=="up" else "down"}">{i["status"]}</span></td></tr>' for i in s["interfaces"])
        fw="".join(f'<tr><td>{r["name"]}</td><td>{r["action"]}</td><td>{r["proto"]}</td><td>{r["src"]}</td><td>{r["dst"]}</td><td>{r["dport"]}</td></tr>' for r in s["firewall"])
        banner=('<div class="ok">Configuration is applied and active.</div>' if s.get("applied") and not s.get("dirty")
                else '<div class="dirty">Configuration has pending changes not yet applied.</div>' if s.get("dirty")
                else '<div class="ok">Running configuration (no pending changes).</div>')
        body=f"""<div class="card"><h2>System status</h2>{banner}
        <h2 style="margin-top:18px">Interfaces</h2><table><tr><th>Port</th><th>Role</th><th>Address</th><th>State</th></tr>{rows}</table></div>
        <div class="card"><h2>Active firewall rules</h2><table><tr><th>Name</th><th>Action</th><th>Proto</th><th>Source</th><th>Dest</th><th>Dport</th></tr>{fw}</table></div>"""
        return page("Status",body,"/dashboard",s)

    def interfaces(self,s):
        rows=""
        for i in s["interfaces"]:
            btn=("drop" if i["enabled"] else "accept")
            lbl=("Disable" if i["enabled"] else "Enable")
            cls=("warn" if i["enabled"] else "")
            rows+=(f'<tr><td>{i["name"]}</td><td>{i["role"]}</td><td>{i["ip"]}</td>'
                   f'<td><span class="pill {"up" if i["status"]=="up" else "down"}">{i["status"]}</span></td>'
                   f'<td><form method="POST" action="/iface-toggle"><input type="hidden" name="name" value="{i["name"]}">'
                   f'<button class="btn {cls}" type="submit">{lbl}</button></form></td></tr>')
        body=f'<div class="card"><h2>Interfaces</h2><table><tr><th>Port</th><th>Role</th><th>Address</th><th>State</th><th>Action</th></tr>{rows}</table></div>'
        return page("Interfaces",body,"/interfaces",s)

    def firewall(self,s,err=None,form=None):
        form=form or {}
        fw="".join(f'<tr><td>{r["name"]}</td><td>{r["action"]}</td><td>{r["proto"]}</td><td>{r["src"]}</td><td>{r["dst"]}</td><td>{r["dport"]}</td></tr>' for r in s["firewall"])
        al=", ".join(s["aliases"].keys())
        def v(k): return html.escape(form.get(k,""))
        errhtml=f'<div class="err">{err}</div>' if err else ""
        body=f"""<div class="card"><h2>Firewall rules</h2>
        <table><tr><th>Name</th><th>Action</th><th>Proto</th><th>Source</th><th>Dest</th><th>Dport</th></tr>{fw}</table></div>
        <div class="card"><h2>Add firewall rule</h2>{errhtml}
        <form method="POST" action="/firewall-add">
        <label>Rule name</label><input name="name" value="{v('name')}">
        <label>Action</label><select name="action"><option value="">-- select --</option>
          <option value="accept" {"selected" if form.get('action')=='accept' else ''}>accept</option>
          <option value="drop" {"selected" if form.get('action')=='drop' else ''}>drop</option>
          <option value="reject" {"selected" if form.get('action')=='reject' else ''}>reject</option></select>
        <label>Protocol</label><select name="proto">
          <option value="tcp" {"selected" if form.get('proto','tcp')=='tcp' else ''}>tcp</option>
          <option value="udp" {"selected" if form.get('proto')=='udp' else ''}>udp</option></select>
        <label>Source (CIDR)</label><input name="src" value="{v('src')}" placeholder="198.51.100.0/24">
        <label>Destination (address alias)</label><input name="dst" value="{v('dst')}" placeholder="address alias">
        <label>Destination port</label><input name="dport" value="{v('dport')}" placeholder="443">
        <div style="margin-top:16px"><button type="submit">Add rule</button></div>
        </form></div>"""
        return page("Firewall",body,"/firewall",s)

    def dhcp(self,s):
        rows=""
        for d in s["dhcp"]:
            lbl=("Disable" if d["enabled"] else "Enable"); cls=("warn" if d["enabled"] else "")
            rows+=(f'<tr><td>{d["subnet"]}</td><td>{d["range"]}</td><td>{d["gw"]}</td>'
                   f'<td><span class="pill {"up" if d["enabled"] else "down"}">{"enabled" if d["enabled"] else "disabled"}</span></td>'
                   f'<td><form method="POST" action="/dhcp-toggle"><input type="hidden" name="subnet" value="{d["subnet"]}">'
                   f'<button class="btn {cls}" type="submit">{lbl}</button></form></td></tr>')
        body=f'<div class="card"><h2>DHCP server</h2><table><tr><th>Subnet</th><th>Range</th><th>Gateway</th><th>State</th><th>Action</th></tr>{rows}</table></div>'
        return page("DHCP",body,"/dhcp",s)

if __name__=="__main__":
    import shutil, sys
    shutil.copy(SEED, STATE)
    port=int(sys.argv[1]) if len(sys.argv)>1 else 8099
    srv=ThreadingHTTPServer(("127.0.0.1",port),H)
    srv.allow_reuse_address=True
    with open(os.path.join(HERE,"lab.pid"),"w") as f: f.write(str(os.getpid()))
    print(f"EdgeRouter ER-LAB mock on http://127.0.0.1:{port}  pid={os.getpid()}")
    srv.serve_forever()
