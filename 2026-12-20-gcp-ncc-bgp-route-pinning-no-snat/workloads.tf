locals {
  workload_startup = <<-EOT
    #!/bin/bash
    # Simple test server: HTTP on 443 (video: server port 443) plus ICMP echo.
    if ! command -v python3 >/dev/null 2>&1; then
      for i in $(seq 1 30); do apt-get update -y && break; sleep 10; done
      apt-get install -y python3
    fi
    cat >/etc/systemd/system/lab-http.service <<'UNIT'
    [Unit]
    Description=Lab HTTP test server on port 443
    After=network-online.target

    [Service]
    ExecStart=/usr/bin/python3 -m http.server 443 --bind 0.0.0.0
    Restart=always

    [Install]
    WantedBy=multi-user.target
    UNIT
    systemctl daemon-reload
    systemctl enable --now lab-http.service
  EOT
}

# ---------------------------------------------------------------------------
# Workload VM A (client) - Project A, us-central1, 10.10.1.10
# ---------------------------------------------------------------------------
resource "google_compute_instance" "vm_a" {
  provider     = google.project_a
  name         = "workload-vm-a"
  zone         = var.zone_a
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
# Workload VM C (server) - Project C, us-east1, 10.30.1.20
# ---------------------------------------------------------------------------
resource "google_compute_instance" "vm_c" {
  provider     = google.project_c
  name         = "workload-vm-c"
  zone         = var.zone_b
  machine_type = var.workload_machine_type
  tags         = ["workload", "iap-ssh"]

  boot_disk {
    initialize_params {
      image = var.vm_image
    }
  }

  network_interface {
    subnetwork = google_compute_subnetwork.spoke_c.id
    network_ip = var.vm_c_ip
  }

  metadata_startup_script = local.workload_startup

  depends_on = [google_compute_router_nat.spoke_c]
}

# ---------------------------------------------------------------------------
# Spoke firewall rules
# ---------------------------------------------------------------------------
resource "google_compute_firewall" "spoke_a_iap_ssh" {
  provider      = google.project_a
  name          = "${var.name_prefix}-spoke-a-iap-ssh"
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
  name          = "${var.name_prefix}-spoke-a-test"
  network       = google_compute_network.spoke_a.id
  direction     = "INGRESS"
  source_ranges = [var.spoke_a_cidr, var.spoke_c_cidr]

  allow {
    protocol = "icmp"
  }

  allow {
    protocol = "tcp"
    ports    = ["80", "443"]
  }
}

resource "google_compute_firewall" "spoke_c_iap_ssh" {
  provider      = google.project_c
  name          = "${var.name_prefix}-spoke-c-iap-ssh"
  network       = google_compute_network.spoke_c.id
  direction     = "INGRESS"
  source_ranges = ["35.235.240.0/20"]
  target_tags   = ["iap-ssh"]

  allow {
    protocol = "tcp"
    ports    = ["22"]
  }
}

resource "google_compute_firewall" "spoke_c_test" {
  provider      = google.project_c
  name          = "${var.name_prefix}-spoke-c-test"
  network       = google_compute_network.spoke_c.id
  direction     = "INGRESS"
  source_ranges = [var.spoke_a_cidr, var.spoke_c_cidr]

  allow {
    protocol = "icmp"
  }

  allow {
    protocol = "tcp"
    ports    = ["80", "443"]
  }
}

# ---------------------------------------------------------------------------
# Cloud NAT for the spoke VMs (package installs only, no external IPs)
# ---------------------------------------------------------------------------
resource "google_compute_router" "spoke_a" {
  provider = google.project_a
  count    = var.enable_cloud_nat ? 1 : 0
  name     = "${var.name_prefix}-spoke-a-nat-router"
  region   = var.region_a
  network  = google_compute_network.spoke_a.id
}

resource "google_compute_router_nat" "spoke_a" {
  provider                           = google.project_a
  count                              = var.enable_cloud_nat ? 1 : 0
  name                               = "${var.name_prefix}-spoke-a-nat"
  router                             = google_compute_router.spoke_a[0].name
  region                             = var.region_a
  nat_ip_allocate_option             = "AUTO_ONLY"
  source_subnetwork_ip_ranges_to_nat = "ALL_SUBNETWORKS_ALL_IP_RANGES"
}

resource "google_compute_router" "spoke_c" {
  provider = google.project_c
  count    = var.enable_cloud_nat ? 1 : 0
  name     = "${var.name_prefix}-spoke-c-nat-router"
  region   = var.region_b
  network  = google_compute_network.spoke_c.id
}

resource "google_compute_router_nat" "spoke_c" {
  provider                           = google.project_c
  count                              = var.enable_cloud_nat ? 1 : 0
  name                               = "${var.name_prefix}-spoke-c-nat"
  router                             = google_compute_router.spoke_c[0].name
  region                             = var.region_b
  nat_ip_allocate_option             = "AUTO_ONLY"
  source_subnetwork_ip_ranges_to_nat = "ALL_SUBNETWORKS_ALL_IP_RANGES"
}

