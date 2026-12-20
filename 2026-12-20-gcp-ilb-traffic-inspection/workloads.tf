locals {
  # Test workloads:
  #  * HTTP server on TCP 80 and TCP 443 (plain HTTP on both ports; the lesson
  #    uses TCP 443) that reports the client source IP it sees
  #  * TCP 3389 listener, to show the NVA policy deny (video: RDP denied)
  #  * ICMP echo
  workload_startup = <<-EOT
    #!/bin/bash
    if ! command -v python3 >/dev/null 2>&1; then
      for i in $(seq 1 30); do apt-get update -y && break; sleep 10; done
      apt-get install -y python3
    fi
    mkdir -p /opt/lab-http
    cat >/opt/lab-http/server.py <<'PY'
    import http.server, socketserver, sys, threading
    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            body = ("server=%s port=%s client_source_ip=%s\n" % (self.server.server_address[0], self.server.server_address[1], self.client_address[0])).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        def log_message(self, fmt, *args):
            sys.stderr.write("%s - %s\n" % (self.client_address[0], fmt % args))
    class S(socketserver.ThreadingMixIn, http.server.HTTPServer):
        daemon_threads = True
    for port in (80, 443, 3389):
        threading.Thread(target=S(("0.0.0.0", port), H).serve_forever, daemon=True).start()
    threading.Event().wait()
    PY
    cat >/etc/systemd/system/lab-http.service <<'UNIT'
    [Unit]
    Description=Lab HTTP test server on ports 80, 443 and 3389
    After=network-online.target

    [Service]
    ExecStart=/usr/bin/python3 /opt/lab-http/server.py
    Restart=always

    [Install]
    WantedBy=multi-user.target
    UNIT
    systemctl daemon-reload
    systemctl enable --now lab-http.service
    apt-get install -y tcpdump || true
  EOT
}

# ---------------------------------------------------------------------------
# Workload VM-A - Spoke A, 10.10.1.10
# ---------------------------------------------------------------------------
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

  depends_on = [google_compute_router_nat.spoke_a]
}

# ---------------------------------------------------------------------------
# Server VM-B - Spoke B, 10.20.1.20
# ---------------------------------------------------------------------------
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

  depends_on = [google_compute_router_nat.spoke_b]
}

# ---------------------------------------------------------------------------
# Spoke firewall rules
# ---------------------------------------------------------------------------
resource "google_compute_firewall" "spoke_a_iap_ssh" {
  name          = "spoke-a-iap-ssh"
  network       = google_compute_network.spoke_a.id
  direction     = "INGRESS"
  source_ranges = local.iap_range
  target_tags   = ["iap-ssh"]

  allow {
    protocol = "tcp"
    ports    = ["22"]
  }
}

resource "google_compute_firewall" "spoke_b_iap_ssh" {
  name          = "spoke-b-iap-ssh"
  network       = google_compute_network.spoke_b.id
  direction     = "INGRESS"
  source_ranges = local.iap_range
  target_tags   = ["iap-ssh"]

  allow {
    protocol = "tcp"
    ports    = ["22"]
  }
}

# Replies / traffic from Spoke B reach VM-A with their original source IPs.
resource "google_compute_firewall" "spoke_a_test" {
  name          = "spoke-a-from-spokes"
  network       = google_compute_network.spoke_a.id
  direction     = "INGRESS"
  source_ranges = [var.spoke_a_cidr, var.spoke_b_cidr]

  allow {
    protocol = "icmp"
  }

  allow {
    protocol = "tcp"
  }

  allow {
    protocol = "udp"
  }
}

resource "google_compute_firewall" "spoke_b_test" {
  name          = "spoke-b-from-spokes"
  network       = google_compute_network.spoke_b.id
  direction     = "INGRESS"
  source_ranges = [var.spoke_a_cidr, var.spoke_b_cidr]

  allow {
    protocol = "icmp"
  }

  allow {
    protocol = "tcp"
  }

  allow {
    protocol = "udp"
  }
}

# ---------------------------------------------------------------------------
# Cloud NAT for the spoke VMs (package installs only, no external IPs).
# Internet-bound traffic from a spoke VM follows the default internet gateway
# route, which is less specific than the /16 inspection routes, so Cloud NAT
# does not create an inspection bypass for Spoke A <-> Spoke B traffic.
# ---------------------------------------------------------------------------
resource "google_compute_router" "spoke_a" {
  count   = var.enable_cloud_nat ? 1 : 0
  name    = "spoke-a-nat-router"
  region  = local.region_a
  network = google_compute_network.spoke_a.id
}

resource "google_compute_router_nat" "spoke_a" {
  count                              = var.enable_cloud_nat ? 1 : 0
  name                               = "spoke-a-nat"
  router                             = google_compute_router.spoke_a[0].name
  region                             = local.region_a
  nat_ip_allocate_option             = "AUTO_ONLY"
  source_subnetwork_ip_ranges_to_nat = "ALL_SUBNETWORKS_ALL_IP_RANGES"
}

resource "google_compute_router" "spoke_b" {
  count   = var.enable_cloud_nat ? 1 : 0
  name    = "spoke-b-nat-router"
  region  = local.region_b
  network = google_compute_network.spoke_b.id
}

resource "google_compute_router_nat" "spoke_b" {
  count                              = var.enable_cloud_nat ? 1 : 0
  name                               = "spoke-b-nat"
  router                             = google_compute_router.spoke_b[0].name
  region                             = local.region_b
  nat_ip_allocate_option             = "AUTO_ONLY"
  source_subnetwork_ip_ranges_to_nat = "ALL_SUBNETWORKS_ALL_IP_RANGES"
}
