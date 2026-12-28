import json, os, urllib.request, time, hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

model = "qwen4-uncensored:latest"
url = os.environ["OLLAMA_BASE_URL"].rstrip("/") + "/api/chat"

class Chat(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_POST(self):
        size = int(self.headers.get("Content-Length", 0))
        if self.path != "/api/chat" or not 0 < size < 32768:
            return self.send_error(400)
        start = time.monotonic()
        try:
            body = json.loads(self.rfile.read(size))
            if body["model"] != model:
                return self.send_error(403)
            payload = dict(model=model, messages=body["messages"], stream=False,
                           think=False, options={"num_predict": 120})
            request = urllib.request.Request(url, json.dumps(payload).encode(),
                                              {"Content-Type": "application/json"})
            with urllib.request.urlopen(request, timeout=900) as response:
                raw = response.read()
            result = json.loads(raw)
            content = result["message"]["content"].encode()
            if result["model"] != model or not content.strip():
                raise ValueError()
        except Exception as error:
            print("upstream failure", type(error).__name__)
            return self.send_error(502)
        print(model, len(content), "bytes", round(time.monotonic()-start, 2),
              "seconds", hashlib.sha256(content).hexdigest()[:12])
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(raw)

ThreadingHTTPServer(("", 9000), Chat).serve_forever()
