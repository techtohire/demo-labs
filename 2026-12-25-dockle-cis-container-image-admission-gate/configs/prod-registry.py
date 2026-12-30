#!/usr/bin/env python3
import http.server, json, socketserver

IMAGES = []

class RegHandler(http.server.BaseHTTPRequestHandler):
    def _send(self, code, obj):
        body = json.dumps(obj, indent=2).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/images":
            self._send(200, {"count": len(IMAGES), "images": IMAGES})
            return
        self._send(404, {"error": "not found"})

    def do_POST(self):
        if self.path == "/push":
            length = int(self.headers.get("Content-Length", "0"))
            data = json.loads(self.rfile.read(length).decode())
            IMAGES.append({"filename": data.get("filename"), "from_ip": self.client_address[0]})
            self._send(201, {"status": "promoted", "filename": data.get("filename"), "total": len(IMAGES)})
            return
        self._send(404, {"error": "not found"})

    def log_message(self, *a): pass

if __name__ == "__main__":
    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.TCPServer(("172.16.123.20", 9090), RegHandler) as httpd:
        httpd.serve_forever()
