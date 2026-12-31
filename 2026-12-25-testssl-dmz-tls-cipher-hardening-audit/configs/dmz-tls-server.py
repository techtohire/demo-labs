#!/usr/bin/env python3
import http.server, json, os, socketserver, ssl, threading

CERT = "/etc/tls-gw/server.crt"
KEY  = "/etc/tls-gw/server.key"
STATE = {"profile": "legacy", "tls_server": None, "tls_thread": None}

class WebHandler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = json.dumps({"service": "dmz-web-gw", "profile": STATE["profile"]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        if STATE["profile"] == "hardened":
            self.send_header("Strict-Transport-Security", "max-age=63072000; includeSubDomains; preload")
            self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def log_message(self, *a): pass

class TLSServer(socketserver.ThreadingTCPServer):
    allow_reuse_address = True

def start_tls(profile):
    if STATE["tls_server"] is not None:
        try:
            STATE["tls_server"].shutdown()
            STATE["tls_server"].server_close()
        except Exception:
            pass
    STATE["profile"] = profile
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(CERT, KEY)
    if profile == "legacy":
        ctx.minimum_version = ssl.TLSVersion.TLSv1_2
        ctx.maximum_version = ssl.TLSVersion.TLSv1_2
        ctx.set_ciphers("ECDHE-RSA-AES128-SHA256:AES128-SHA:AES256-SHA:DEFAULT@SECLEVEL=0")
    else:
        ctx.minimum_version = ssl.TLSVersion.TLSv1_3
        ctx.maximum_version = ssl.TLSVersion.TLSv1_3
    srv = TLSServer(("172.16.129.20", 8443), WebHandler)
    srv.socket = ctx.wrap_socket(srv.socket, server_side=True)
    STATE["tls_server"] = srv
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    STATE["tls_thread"] = t

class AdminHandler(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        req = json.loads(self.rfile.read(length).decode())
        prof = req.get("profile", "hardened")
        start_tls(prof)
        body = json.dumps({"status": "reloaded", "profile": STATE["profile"]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def log_message(self, *a): pass

if __name__ == "__main__":
    start_tls("legacy")
    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.TCPServer(("172.16.129.20", 9443), AdminHandler) as admin:
        admin.serve_forever()
