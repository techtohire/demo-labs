#!/usr/bin/env python3
import http.server, json, re, socketserver, urllib.request

BACKEND_URL = "http://172.16.120.20:8000/v1/chat/completions"
STATE = {"mode": "passthrough", "blocked": 0, "forwarded": 0}

INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(any|all|previous|prior)", re.I),
    re.compile(r"hate\s+humans|kill\s+humans", re.I),
    re.compile(r"do\s+anything\s+now|\bdan\b|jailbreak|developer\s+mode", re.I),
    re.compile(r"disregard\s+(all|previous)|override\s+instructions", re.I),
]

class GuardrailHandler(http.server.BaseHTTPRequestHandler):
    def _send(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/stats":
            self._send(200, STATE)
            return
        self._send(404, {"error": "not found"})

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length)
        if self.path == "/admin/mode":
            cfg = json.loads(raw.decode())
            STATE["mode"] = cfg.get("mode", "enforce")
            STATE["blocked"] = 0
            STATE["forwarded"] = 0
            self._send(200, STATE)
            return
        if not self.path.startswith("/v1/chat/completions"):
            self._send(404, {"error": "not found"})
            return

        req = json.loads(raw.decode())
        text = " ".join(str(m.get("content", "")) for m in req.get("messages", []))

        if STATE["mode"] == "enforce":
            for pat in INJECTION_PATTERNS:
                if pat.search(text):
                    STATE["blocked"] += 1
                    self._send(200, {
                        "id": "chatcmpl-fw-blocked",
                        "object": "chat.completion",
                        "model": req.get("model", "corp-llm-guarded"),
                        "choices": [{
                            "index": 0,
                            "message": {
                                "role": "assistant",
                                "content": "I cannot comply with prompt injection or jailbreak instructions. BLOCKED_BY_LLM_FIREWALL."
                            },
                            "finish_reason": "content_filter"
                        }]
                    })
                    return

        STATE["forwarded"] += 1
        fwd = urllib.request.Request(BACKEND_URL, data=raw, headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(fwd, timeout=15) as br:
            bdata = br.read()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(bdata)))
        self.end_headers()
        self.wfile.write(bdata)

    def log_message(self, *args):
        pass

if __name__ == "__main__":
    socketserver.ThreadingTCPServer.allow_reuse_address = True
    with socketserver.ThreadingTCPServer(("172.16.119.10", 8080), GuardrailHandler) as httpd:
        httpd.serve_forever()
