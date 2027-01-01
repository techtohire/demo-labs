#!/usr/bin/env python3
"""Real TLS/HTTPS lab servers (External-C2 :8443, Legit-Web :443, Status-API :443)."""
import http.server, ssl, sys, os, json, random

role = sys.argv[1]
bind_ip = sys.argv[2]
port = int(sys.argv[3])
cert_file = sys.argv[4]
key_file = sys.argv[5]

class LabHandler(http.server.BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        pass
    def do_GET(self):
        if role == 'c2':
            body = json.dumps({'status': 'sleep', 'cmd': 'noop', 'seq': 'heartbeat-001', 'pad': 'A' * 120}).encode()
        elif role == 'status':
            body = json.dumps({'service': 'corp-healthcheck', 'ok': True, 'region': 'us-west-1'}).encode()
        else:
            sz = int(self.path.split('sz=')[-1]) if 'sz=' in self.path else random.randint(400, 32000)
            body = ('<html><body><h1>Corp Partner Portal</h1><p>' + ('X' * sz) + '</p></body></html>').encode()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json' if role != 'web' else 'text/html')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Connection', 'close')
        self.end_headers()
        self.wfile.write(body)

httpd = http.server.ThreadingHTTPServer((bind_ip, port), LabHandler)
ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
ctx.load_cert_chain(certfile=cert_file, keyfile=key_file)
httpd.socket = ctx.wrap_socket(httpd.socket, server_side=True)
httpd.serve_forever()
