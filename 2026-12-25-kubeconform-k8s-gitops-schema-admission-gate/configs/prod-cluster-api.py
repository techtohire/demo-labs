#!/usr/bin/env python3
import http.server, json, socketserver

APPLIED = []

class ClusterHandler(http.server.BaseHTTPRequestHandler):
    def _send(self, code, obj):
        body = json.dumps(obj, indent=2).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/manifests":
            self._send(200, {"count": len(APPLIED), "manifests": APPLIED})
            return
        self._send(404, {"error": "not found"})

    def do_POST(self):
        if self.path == "/apply":
            length = int(self.headers.get("Content-Length", "0"))
            data = json.loads(self.rfile.read(length).decode())
            APPLIED.append({"filename": data.get("filename"), "valid_resources": data.get("valid_resources"), "from_ip": self.client_address[0]})
            self._send(201, {"status": "applied", "filename": data.get("filename"), "total": len(APPLIED)})
            return
        self._send(404, {"error": "not found"})

    def log_message(self, *a): pass

if __name__ == "__main__":
    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.TCPServer(("172.16.126.20", 9090), ClusterHandler) as httpd:
        httpd.serve_forever()
