#!/usr/bin/env python3
import http.server, json, socketserver, threading

LOCK = threading.Lock()
COUNTER = 0

class APIHandler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        global COUNTER
        if self.path.startswith("/fault"):
            with LOCK:
                COUNTER += 1
                fail = (COUNTER % 4 == 0)
            if fail:
                body = json.dumps({"error": "upstream_overload"}).encode()
                self.send_response(503)
            else:
                body = json.dumps({"status": "ok"}).encode()
                self.send_response(200)
        else:
            body = json.dumps({"status": "ok", "as": 65352}).encode()
            self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def log_message(self, *a): pass

if __name__ == "__main__":
    socketserver.ThreadingTCPServer.allow_reuse_address = True
    with socketserver.ThreadingTCPServer(("172.16.133.20", 8080), APIHandler) as httpd:
        httpd.serve_forever()
