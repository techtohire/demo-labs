# ---------------------------------------------------------------------------
# Workload VM-A (Spoke A, 10.10.1.10) & Server VM-B (Spoke B, 10.20.1.20)
# Both private spokes attach to the Hub Trust VPC.
# Each VM runs simple HTTP listeners on 80, 443, and 3389 so you can test:
#   - East-West allowed (TCP 443) and denied (TCP 3389) via Trust ILB 10.0.1.50
#   - North-South Internet Egress via Trust ILB -> NVA -> Cloud NAT on Untrust
#   - North-South Internet Ingress via External Passthrough NLB -> NVA -> VM-A
# ---------------------------------------------------------------------------
locals {
  workload_startup = <<-EOF
    #!/usr/bin/env bash
    set -euxo pipefail
    cat >/usr/local/bin/echo-server.py <<'PY'
    import http.server, socketserver, threading, socket

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            body = f"host={socket.gethostname()} port={self.server.server_port} client={self.client_address[0]}\n".encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        def log_message(self, *args):
            pass

    def serve(port):
        socketserver.TCPServer.allow_reuse_address = True
        with socketserver.TCPServer(("0.0.0.0", port), H) as s:
            s.serve_forever()

    for p in (80, 443, 3389):
        threading.Thread(target=serve, args=(p,), daemon=True).start()
    threading.Event().wait()
    PY
    cat >/etc/systemd/system/echo-server.service <<'UNIT'
    [Unit]
    Description=Lab HTTP echo listeners on 80, 443, and 3389
    After=network-online.target

    [Service]
    ExecStart=/usr/bin/python3 /usr/local/bin/echo-server.py
    Restart=always

    [Install]
    WantedBy=multi-user.target
    UNIT
    systemctl daemon-reload
    systemctl enable --now echo-server.service
  EOF
}

resource "google_compute_instance" "vm_a" {
  name         = "vm-a"
  zone         = local.zone_vm_a
  machine_type = var.workload_machine_type
  tags         = ["workload", "iap-ssh"]

  boot_disk {
    initialize_params {
      image = var.vm_image
    }
  }

  network_interface {
    subnetwork = google_compute_subnetwork.spoke_a.id
    network_ip = var.vm_a_ip
  }

  metadata_startup_script = local.workload_startup
}

resource "google_compute_instance" "vm_b" {
  name         = "vm-b"
  zone         = local.zone_vm_b
  machine_type = var.workload_machine_type
  tags         = ["workload", "iap-ssh"]

  boot_disk {
    initialize_params {
      image = var.vm_image
    }
  }

  network_interface {
    subnetwork = google_compute_subnetwork.spoke_b.id
    network_ip = var.vm_b_ip
  }

  metadata_startup_script = local.workload_startup
}
