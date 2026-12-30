#!/usr/bin/env python3
import base64, http.server, json, os, socketserver, subprocess, tempfile, urllib.request

PROD_URL = "http://172.16.123.20:9090/push"

class DockleGateHandler(http.server.BaseHTTPRequestHandler):
    def _send(self, code, obj):
        body = json.dumps(obj, indent=2).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        if self.path != "/admit":
            self._send(404, {"error": "not found"})
            return
        length = int(self.headers.get("Content-Length", "0"))
        req = json.loads(self.rfile.read(length).decode())
        name = os.path.basename(req.get("filename", "image.tar"))
        raw_tar = base64.b64decode(req["tar_b64"])

        with tempfile.TemporaryDirectory() as td:
            tar_path = os.path.join(td, name)
            with open(tar_path, "wb") as f:
                f.write(raw_tar)
            proc = subprocess.run(
                ["/usr/local/bin/dockle", "--input", tar_path, "-f", "json", "--no-color"],
                capture_output=True, text=True, timeout=30
            )
            report = json.loads(proc.stdout)
            summary = report.get("summary", {})
            details = report.get("details") or []
            blocking = [d for d in details if d.get("level", "").upper() in ("FATAL", "WARN")]
            codes = [d["code"] for d in blocking]

            if summary.get("fatal", 0) > 0 or summary.get("warn", 0) > 0 or blocking:
                self._send(403, {
                    "decision": "DENY",
                    "filename": name,
                    "summary": summary,
                    "blocking_codes": codes,
                    "blocking_details": blocking,
                })
                return

            fwd = urllib.request.Request(
                PROD_URL,
                data=json.dumps({"filename": name, "summary": summary}).encode(),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(fwd, timeout=15) as pr:
                prod_resp = json.loads(pr.read().decode())
            self._send(200, {
                "decision": "ALLOW",
                "filename": name,
                "summary": summary,
                "promoted": prod_resp,
            })

    def log_message(self, *a): pass

if __name__ == "__main__":
    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.TCPServer(("172.16.122.10", 8080), DockleGateHandler) as httpd:
        httpd.serve_forever()
