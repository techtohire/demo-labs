# ---------------------------------------------------------------------------
# Multi-NIC NVA pair (Debian acting as a stateful firewall / router)
#   NVA-1: nic0 10.0.1.11 (Trust)   nic1 10.0.2.11 (Untrust)
#   NVA-2: nic0 10.0.1.12 (Trust)   nic1 10.0.2.12 (Untrust)
# can_ip_forward = true on both (video: mandatory, cannot be changed later).
# No external IPs; administration is over IAP TCP forwarding through nic0.
# ---------------------------------------------------------------------------
resource "google_compute_instance" "nva1" {
  name           = "nva-1"
  zone           = var.zone_nva1
  machine_type   = var.nva_machine_type
  can_ip_forward = true
  tags           = ["nva", "iap-ssh"]

  boot_disk {
    initialize_params {
      image = var.vm_image
    }
  }

  # nic0 - Trust VPC
  network_interface {
    subnetwork = google_compute_subnetwork.trust.id
    network_ip = var.nva1_trust_ip
  }

  # nic1 - Untrust VPC
  network_interface {
    subnetwork = google_compute_subnetwork.untrust.id
    network_ip = var.nva1_untrust_ip
  }

  metadata_startup_script = templatefile("${path.module}/templates/nva_startup.sh.tftpl", {
    nva_name          = "nva-1"
    trust_ip          = var.nva1_trust_ip
    untrust_ip        = var.nva1_untrust_ip
    spoke_a_cidr      = var.spoke_a_cidr
    spoke_b_cidr      = var.spoke_b_cidr
    health_check_port = var.health_check_port
    stateful          = var.stateful_inspection
    denied_tcp_ports  = var.denied_tcp_ports
  })

  depends_on = [google_compute_router_nat.trust]
}

resource "google_compute_instance" "nva2" {
  name           = "nva-2"
  zone           = var.zone_nva2
  machine_type   = var.nva_machine_type
  can_ip_forward = true
  tags           = ["nva", "iap-ssh"]

  boot_disk {
    initialize_params {
      image = var.vm_image
    }
  }

  network_interface {
    subnetwork = google_compute_subnetwork.trust.id
    network_ip = var.nva2_trust_ip
  }

  network_interface {
    subnetwork = google_compute_subnetwork.untrust.id
    network_ip = var.nva2_untrust_ip
  }

  metadata_startup_script = templatefile("${path.module}/templates/nva_startup.sh.tftpl", {
    nva_name          = "nva-2"
    trust_ip          = var.nva2_trust_ip
    untrust_ip        = var.nva2_untrust_ip
    spoke_a_cidr      = var.spoke_a_cidr
    spoke_b_cidr      = var.spoke_b_cidr
    health_check_port = var.health_check_port
    stateful          = var.stateful_inspection
    denied_tcp_ports  = var.denied_tcp_ports
  })

  depends_on = [google_compute_router_nat.trust]
}

# ---------------------------------------------------------------------------
# Cloud NAT on the Trust VPC: lets the NVAs install packages (they have no
# external IP). The NVAs' own outbound traffic uses the default internet
# gateway route of the Trust VPC; inspected spoke traffic is never SNATed.
# ---------------------------------------------------------------------------
resource "google_compute_router" "trust" {
  count   = var.enable_cloud_nat ? 1 : 0
  name    = "hub-trust-nat-router"
  region  = var.region
  network = google_compute_network.trust.id
}

resource "google_compute_router_nat" "trust" {
  count                              = var.enable_cloud_nat ? 1 : 0
  name                               = "hub-trust-nat"
  router                             = google_compute_router.trust[0].name
  region                             = var.region
  nat_ip_allocate_option             = "AUTO_ONLY"
  source_subnetwork_ip_ranges_to_nat = "ALL_SUBNETWORKS_ALL_IP_RANGES"
}

# ---------------------------------------------------------------------------
# Hub firewall rules
# ---------------------------------------------------------------------------
locals {
  health_check_ranges = ["35.191.0.0/16", "130.211.0.0/22"]
  iap_range           = ["35.235.240.0/20"]
}

# IAP SSH to the NVAs (nic0, Trust VPC)
resource "google_compute_firewall" "trust_iap_ssh" {
  name          = "hub-trust-iap-ssh"
  network       = google_compute_network.trust.id
  direction     = "INGRESS"
  source_ranges = local.iap_range
  target_tags   = ["iap-ssh"]

  allow {
    protocol = "tcp"
    ports    = ["22"]
  }
}

# ILB health checks -> NVA nic0 (Trust)
resource "google_compute_firewall" "trust_health_checks" {
  name          = "hub-trust-ilb-health-checks"
  network       = google_compute_network.trust.id
  direction     = "INGRESS"
  source_ranges = local.health_check_ranges
  target_tags   = ["nva"]

  allow {
    protocol = "tcp"
    ports    = [tostring(var.health_check_port)]
  }
}

# ILB health checks -> NVA nic1 (Untrust)
resource "google_compute_firewall" "untrust_health_checks" {
  name          = "hub-untrust-ilb-health-checks"
  network       = google_compute_network.untrust.id
  direction     = "INGRESS"
  source_ranges = local.health_check_ranges
  target_tags   = ["nva"]

  allow {
    protocol = "tcp"
    ports    = [tostring(var.health_check_port)]
  }
}

# Inspected traffic arriving from Spoke A through the Forward ILB (Trust).
# VPC firewall rules only decide what reaches the NVA; the NVA policy decides
# what is allowed through (e.g. TCP 3389 is denied on the NVA).
resource "google_compute_firewall" "trust_from_spoke_a" {
  name          = "hub-trust-from-spoke-a"
  network       = google_compute_network.trust.id
  direction     = "INGRESS"
  source_ranges = [var.spoke_a_cidr]
  target_tags   = ["nva"]

  allow {
    protocol = "tcp"
  }

  allow {
    protocol = "udp"
  }

  allow {
    protocol = "icmp"
  }
}

# Replies from Spoke B to Spoke A, arriving through the Return ILB (Untrust),
# plus Spoke B initiated traffic.
resource "google_compute_firewall" "untrust_from_spokes" {
  name          = "hub-untrust-from-spokes"
  network       = google_compute_network.untrust.id
  direction     = "INGRESS"
  source_ranges = [var.spoke_a_cidr, var.spoke_b_cidr]
  target_tags   = ["nva"]

  allow {
    protocol = "tcp"
  }

  allow {
    protocol = "udp"
  }

  allow {
    protocol = "icmp"
  }
}

# Packets that an NVA forwards out of nic0 toward Spoke A leave the Trust VPC as
# egress (allowed by the implied allow-egress rule) with the original Spoke B
# source address. Spoke B is not peered with the Trust VPC, so no extra ingress
# rule is needed on the Trust side.
