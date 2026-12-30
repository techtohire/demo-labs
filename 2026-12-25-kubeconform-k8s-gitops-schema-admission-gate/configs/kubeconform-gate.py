#!/usr/bin/env python3
import http.server, json, os, socketserver, subprocess, tempfile, urllib.request

CLUSTER_URL = "http://172.16.126.20:9090/apply"
SCHEMA_CACHE = "/etc/kubeconform/cache"

class KubeconformGateHandler(http.server.BaseHTTPRequestHandler):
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
        name = os.path.basename(req.get("filename", "manifest.yaml"))
        yaml_txt = req.get("content", "")

        with tempfile.TemporaryDirectory() as td:
            yp = os.path.join(td, name)
            with open(yp, "w") as f:
                f.write(yaml_txt)
            proc = subprocess.run(
                ["/usr/local/bin/kubeconform", "-strict", "-summary", "-cache", SCHEMA_CACHE, "-output", "json", yp],
                capture_output=True, text=True, timeout=20
            )
            parsed = json.loads(proc.stdout) if proc.stdout.strip() else {}
            resources = parsed.get("resources") or []
            summary = parsed.get("summary") or {}
            invalid = [r for r in resources if r.get("status") in ("statusInvalid", "statusError")]

            if proc.returncode != 0 or summary.get("invalid", 0) > 0 or summary.get("errors", 0) > 0 or invalid:
                self._send(403, {
                    "decision": "DENY",
                    "filename": name,
                    "summary": summary,
                    "errors": [r.get("msg") for r in invalid],
                })
                return

            fwd = urllib.request.Request(
                CLUSTER_URL,
                data=json.dumps({"filename": name, "valid_resources": summary.get("valid", 0)}).encode(),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(fwd, timeout=15) as cr:
                cresp = json.loads(cr.read().decode())
            self._send(200, {
                "decision": "ALLOW",
                "filename": name,
                "summary": summary,
                "applied": cresp,
            })

    def log_message(self, *a): pass

if __name__ == "__main__":
    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.TCPServer(("172.16.125.10", 8080), KubeconformGateHandler) as httpd:
        httpd.serve_forever()
