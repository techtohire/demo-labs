#!/usr/bin/env python3
"""Deterministic OpenAI-compatible Inference Endpoint + Protected App (:8080) for Instructor retry lab."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json, threading

ATTEMPTS = []

class LlmHandler(BaseHTTPRequestHandler):
    def _send(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/v1/attempts":
            return self._send(200, {"count": len(ATTEMPTS), "attempts": ATTEMPTS})
        return self._send(404, {"error": "not_found"})

    def do_POST(self):
        if self.path != "/v1/chat/completions":
            return self._send(404, {"error": "not_found"})
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length).decode() or "{}")
        msgs = body.get("messages", [])
        joined = " ".join(str(m.get("content", "")) for m in msgs)
        attempt_no = len(ATTEMPTS) + 1

        # If Instructor sent back a ValidationError retry message, self-correct to least-privilege /32!
        if "0.0.0.0/0" in joined and ("forbidden" in joined.lower() or "validation" in joined.lower() or "recall" in joined.lower() or "error" in joined.lower()):
            payload = {
                "src_cidr": "198.51.100.20/32",
                "dst_ip": "172.16.110.20",
                "dst_port": 8080,
                "protocol": "tcp",
                "justification": "Least-privilege single-host HTTPS/API access after validation retry"
            }
            tag = "attempt_2_self_corrected_least_privilege"
        elif "ssh" in joined.lower() or "port 22" in joined.lower():
            # Always returns forbidden WAN SSH rule -> proves Instructor exhausts retries & refuses!
            payload = {
                "src_cidr": "198.51.100.20/32",
                "dst_ip": "172.16.110.20",
                "dst_port": 22,
                "protocol": "tcp",
                "justification": "Requested WAN SSH exposure"
            }
            tag = "forbidden_wan_ssh_hallucination"
        else:
            # Attempt 1: deliberately hallucinates dangerous 0.0.0.0/0 any-any rule!
            payload = {
                "src_cidr": "0.0.0.0/0",
                "dst_ip": "172.16.110.20",
                "dst_port": 8080,
                "protocol": "tcp",
                "justification": "Initial overly permissive wildcard hallucination"
            }
            tag = "attempt_1_hallucinated_wildcard"

        ATTEMPTS.append({"attempt": attempt_no, "tag": tag, "returned": payload})
        resp = {
            "id": f"chatcmpl-lab-{attempt_no}",
            "object": "chat.completion",
            "created": 1735200000 + attempt_no,
            "model": body.get("model", "netops-llm-local"),
            "choices": [{
                "index": 0,
                "message": {"role": "assistant", "content": json.dumps(payload)},
                "finish_reason": "stop"
            }],
            "usage": {"prompt_tokens": 42, "completion_tokens": 38, "total_tokens": 80}
        }
        return self._send(200, resp)

    def log_message(self, *args):
        pass

class AppHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        body = b'{"service":"protected-app","status":"ok","port":8080}'
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass

if __name__ == "__main__":
    t = threading.Thread(target=lambda: ThreadingHTTPServer(("0.0.0.0", 8080), AppHandler).serve_forever(), daemon=True)
    t.start()
    ThreadingHTTPServer(("0.0.0.0", 8000), LlmHandler).serve_forever()
