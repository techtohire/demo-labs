#!/usr/bin/env python3
"""Lab TLS-terminating reverse proxy on 127.0.0.1:8443.
Reads proxy.conf (JSON: upstream_host, upstream_port, cert, key).
 - upstream_* is re-read on EVERY request, so fixing the dead-upstream fault takes effect immediately.
 - the TLS cert is loaded at startup, so fixing the wrong-SAN/expired cert needs 'svc.sh restart proxy'.
Faults live in proxy.conf (dead upstream_port) and in the cert (wrong SAN / expired). LAB ONLY."""
import json, ssl, sys, http.client
from http.server import BaseHTTPRequestHandler, HTTPServer
CONF = sys.argv[1] if len(sys.argv) > 1 else "sandbox/proxy.conf"
def cfg(): return json.load(open(CONF))
class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.0"
    def log_message(self, *a): sys.stderr.write("[proxy] "+(a[0]%a[1:])+"\n"); sys.stderr.flush()
    def do_GET(self):
        c = cfg()
        try:
            up = http.client.HTTPConnection(c["upstream_host"], int(c["upstream_port"]), timeout=3)
            up.request("GET", self.path); r = up.getresponse(); body = r.read()
            self.send_response(r.status)
            self.send_header("Content-Type", r.getheader("Content-Type","text/html"))
            self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
        except Exception as e:
            msg = f"502 Bad Gateway: upstream {c['upstream_host']}:{c['upstream_port']} unreachable ({e})\n".encode()
            self.log_message("upstream connect failed to %s:%s - %s", c["upstream_host"], c["upstream_port"], e)
            self.send_response(502); self.send_header("Content-Type","text/plain")
            self.send_header("Content-Length",str(len(msg))); self.end_headers(); self.wfile.write(msg)
c = cfg()
httpd = HTTPServer(("127.0.0.1", 8443), H)
ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
ctx.load_cert_chain(c["cert"], c["key"])
httpd.socket = ctx.wrap_socket(httpd.socket, server_side=True)
sys.stderr.write(f"[proxy] listening https://127.0.0.1:8443 -> {c['upstream_host']}:{c['upstream_port']} cert={c['cert']}\n"); sys.stderr.flush()
httpd.serve_forever()
