job "net-probe-service" {
  datacenters = ["lab-dc1"]
  type        = "service"

  group "probe" {
    count = 2

    network {
      port "http" {}
    }

    task "health-responder" {
      driver = "raw_exec"

      config {
        command = "/usr/bin/python3"
        args    = ["local/probe_server.py"]
      }

      template {
        destination = "local/probe_server.py"
        data        = <<EOF
import http.server, json, os, socketserver

PORT = int(os.environ.get("NOMAD_PORT_http", "18080"))
ALLOC = os.environ.get("NOMAD_SHORT_ALLOC_ID", "unknown")

class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        payload = {
            "service": "net-probe-service",
            "alloc_id": ALLOC,
            "sample_targets": ["192.0.2.10", "198.51.100.20", "203.0.113.30"],
            "status": "healthy"
        }
        body = json.dumps(payload, indent=2).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def log_message(self, fmt, *args):
        print(f"[net-probe alloc={ALLOC}] " + (fmt % args), flush=True)

print(f"Starting net-probe-service on 127.0.0.1:{PORT} (alloc {ALLOC})", flush=True)
with socketserver.TCPServer(("127.0.0.1", PORT), Handler) as httpd:
    httpd.serve_forever()
EOF
      }

      resources {
        cpu    = 100
        memory = 64
      }
    }
  }
}
