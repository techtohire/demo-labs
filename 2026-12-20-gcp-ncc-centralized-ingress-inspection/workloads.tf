locals {
  spoke_nat = !local.no_snat && var.enable_spoke_cloud_nat

  workload_startup = <<-EOT
    #!/bin/bash
    # Test web server on port 80. It reports the client source IP as seen by the
    # server, which shows the difference between the patterns:
    #   snat                  -> the NVA Trust IP (10.100.1.10 / 10.100.2.10)
    #   no_snat_default_route -> the real internet client IP
    mkdir -p /opt/lab-http
    cat >/opt/lab-http/server.py <<'PY'
    import http.server
    import socket
    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            body = ("server=%s hostname=%s client_source_ip=%s\n" % (
                self.server.server_address[0], socket.gethostname(), self.client_address[0])).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
    http.server.ThreadingHTTPServer(("0.0.0.0", 80), H).serve_forever()
    PY
    cat >/etc/systemd/system/lab-http.service <<'UNIT'
    [Unit]
    Description=Lab HTTP test server on port 80
    After=network-online.target

    [Service]
    ExecStart=/usr/bin/python3 /opt/lab-http/server.py
    Restart=always

    [Install]
    WantedBy=multi-user.target
    UNIT
    systemctl daemon-reload
    systemctl enable --now lab-http.service
  EOT
}

# ---------------------------------------------------------------------------
# Web VM - Project A, VPC-A, us-central1, 10.10.1.10 (published on VIP port 80)
# ---------------------------------------------------------------------------
resource "google_compute_instance" "vm_a" {
  provider     = google.project_a
  name         = "web-a"
  zone         = var.zone_vm_a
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
# Web VM - Project B, VPC-B, europe-west1, 10.20.1.10 (published on VIP port 8080)
# ---------------------------------------------------------------------------
resource "google_compute_instance" "vm_b" {
  provider     = google.project_b
  name         = "web-b"
  zone         = var.zone_vm_b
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
  provider      = google.project_a
  name          = "vpc-a-iap-ssh"
  network       = google_compute_network.spoke_a.id
  direction     = "INGRESS"
  source_ranges = local.iap_range
  target_tags   = ["iap-ssh"]

  allow {
    protocol = "tcp"
    ports    = ["22"]
  }
}

# Inspected ingress arrives from the NVA Trust IPs (Pattern 1) or with the
# original internet client IP (Pattern 2), so allow the web ports from any
# source; the NVA is the enforcement point.
resource "google_compute_firewall" "spoke_a_web" {
  provider      = google.project_a
  name          = "vpc-a-web"
  network       = google_compute_network.spoke_a.id
  direction     = "INGRESS"
  source_ranges = ["0.0.0.0/0"]
  target_tags   = ["workload"]

  allow {
    protocol = "icmp"
  }

  allow {
    protocol = "tcp"
    ports    = ["80", "443"]
  }
}

resource "google_compute_firewall" "spoke_b_iap_ssh" {
  provider      = google.project_b
  name          = "vpc-b-iap-ssh"
  network       = google_compute_network.spoke_b.id
  direction     = "INGRESS"
  source_ranges = local.iap_range
  target_tags   = ["iap-ssh"]

  allow {
    protocol = "tcp"
    ports    = ["22"]
  }
}

resource "google_compute_firewall" "spoke_b_web" {
  provider      = google.project_b
  name          = "vpc-b-web"
  network       = google_compute_network.spoke_b.id
  direction     = "INGRESS"
  source_ranges = ["0.0.0.0/0"]
  target_tags   = ["workload"]

  allow {
    protocol = "icmp"
  }

  allow {
    protocol = "tcp"
    ports    = ["80", "443"]
  }
}

# ---------------------------------------------------------------------------
# Cloud NAT for the spoke VMs - Pattern 1 (snat) only. In Pattern 2 the spoke
# default route is removed, and spoke egress follows the NCC default route.
# ---------------------------------------------------------------------------
resource "google_compute_router" "spoke_a" {
  provider = google.project_a
  count    = local.spoke_nat ? 1 : 0
  name     = "vpc-a-nat-router"
  region   = var.region_a
  network  = google_compute_network.spoke_a.id
}

resource "google_compute_router_nat" "spoke_a" {
  provider                           = google.project_a
  count                              = local.spoke_nat ? 1 : 0
  name                               = "vpc-a-nat"
  router                             = google_compute_router.spoke_a[0].name
  region                             = var.region_a
  nat_ip_allocate_option             = "AUTO_ONLY"
  source_subnetwork_ip_ranges_to_nat = "ALL_SUBNETWORKS_ALL_IP_RANGES"
}

resource "google_compute_router" "spoke_b" {
  provider = google.project_b
  count    = local.spoke_nat ? 1 : 0
  name     = "vpc-b-nat-router"
  region   = var.region_b
  network  = google_compute_network.spoke_b.id
}

resource "google_compute_router_nat" "spoke_b" {
  provider                           = google.project_b
  count                              = local.spoke_nat ? 1 : 0
  name                               = "vpc-b-nat"
  router                             = google_compute_router.spoke_b[0].name
  region                             = var.region_b
  nat_ip_allocate_option             = "AUTO_ONLY"
  source_subnetwork_ip_ranges_to_nat = "ALL_SUBNETWORKS_ALL_IP_RANGES"
}
