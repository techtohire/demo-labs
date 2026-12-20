locals {
  workload_startup = <<-EOT
    #!/bin/bash
    # Simple test server: HTTP on port 80 (shows the client source IP as seen by
    # the server, to prove no SNAT) plus ICMP echo.
    if ! command -v python3 >/dev/null 2>&1; then
      for i in $(seq 1 30); do apt-get update -y && break; sleep 10; done
      apt-get install -y python3
    fi
    mkdir -p /opt/lab-http
    cat >/opt/lab-http/server.py <<'PY'
    import http.server
    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            body = ("server=%s client_source_ip=%s\n" % (self.server.server_address[0], self.client_address[0])).encode()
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
    apt-get install -y tcpdump || true
  EOT
}

# ---------------------------------------------------------------------------
# VM-A - Project A, VPC-A, us-central1, 10.10.1.10
# ---------------------------------------------------------------------------
resource "google_compute_instance" "vm_a" {
  provider     = google.project_a
  name         = "vm-a"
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
# VM-B - Project B, VPC-B, europe-west1, 10.20.1.10
# ---------------------------------------------------------------------------
resource "google_compute_instance" "vm_b" {
  provider     = google.project_b
  name         = "vm-b"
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
  source_ranges = ["35.235.240.0/20"]
  target_tags   = ["iap-ssh"]

  allow {
    protocol = "tcp"
    ports    = ["22"]
  }
}

resource "google_compute_firewall" "spoke_a_test" {
  provider      = google.project_a
  name          = "vpc-a-test"
  network       = google_compute_network.spoke_a.id
  direction     = "INGRESS"
  source_ranges = [var.spoke_a_cidr, var.spoke_b_cidr]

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
  source_ranges = ["35.235.240.0/20"]
  target_tags   = ["iap-ssh"]

  allow {
    protocol = "tcp"
    ports    = ["22"]
  }
}

resource "google_compute_firewall" "spoke_b_test" {
  provider      = google.project_b
  name          = "vpc-b-test"
  network       = google_compute_network.spoke_b.id
  direction     = "INGRESS"
  source_ranges = [var.spoke_a_cidr, var.spoke_b_cidr]

  allow {
    protocol = "icmp"
  }

  allow {
    protocol = "tcp"
    ports    = ["80", "443"]
  }
}

# ---------------------------------------------------------------------------
# Cloud NAT for the spoke VMs (package installs only, no external IPs).
# Spoke VMs have no default route to the internet through the NCC hub, so this
# does not create an inspection bypass for VPC-A <-> VPC-B traffic.
# ---------------------------------------------------------------------------
resource "google_compute_router" "spoke_a" {
  provider = google.project_a
  count    = var.enable_cloud_nat ? 1 : 0
  name     = "vpc-a-nat-router"
  region   = var.region_a
  network  = google_compute_network.spoke_a.id
}

resource "google_compute_router_nat" "spoke_a" {
  provider                           = google.project_a
  count                              = var.enable_cloud_nat ? 1 : 0
  name                               = "vpc-a-nat"
  router                             = google_compute_router.spoke_a[0].name
  region                             = var.region_a
  nat_ip_allocate_option             = "AUTO_ONLY"
  source_subnetwork_ip_ranges_to_nat = "ALL_SUBNETWORKS_ALL_IP_RANGES"
}

resource "google_compute_router" "spoke_b" {
  provider = google.project_b
  count    = var.enable_cloud_nat ? 1 : 0
  name     = "vpc-b-nat-router"
  region   = var.region_b
  network  = google_compute_network.spoke_b.id
}

resource "google_compute_router_nat" "spoke_b" {
  provider                           = google.project_b
  count                              = var.enable_cloud_nat ? 1 : 0
  name                               = "vpc-b-nat"
  router                             = google_compute_router.spoke_b[0].name
  region                             = var.region_b
  nat_ip_allocate_option             = "AUTO_ONLY"
  source_subnetwork_ip_ranges_to_nat = "ALL_SUBNETWORKS_ALL_IP_RANGES"
}
