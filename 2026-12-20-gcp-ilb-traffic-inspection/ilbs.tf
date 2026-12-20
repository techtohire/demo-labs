# ---------------------------------------------------------------------------
# Forward ILB (Trust side) - Internal Passthrough Network Load Balancer
# VIP 10.0.1.50, backends NVA-1 nic0 and NVA-2 nic0.
# Return ILB (Untrust side)
# VIP 10.0.2.50, backends NVA-1 nic1 and NVA-2 nic1.
#
# Both ILBs use the same backends, the same session affinity and the same health
# check settings, which is required for symmetric hashing so that both
# directions of a flow land on the same NVA.
# ---------------------------------------------------------------------------

# Health check: TCP probe to the listener started by the NVA startup script.
# Video: "Unhealthy threshold: 3 probes -> Drain NVA".
resource "google_compute_health_check" "nva" {
  name                = "${var.name_prefix}-nva-hc"
  check_interval_sec  = 5
  timeout_sec         = 5
  healthy_threshold   = 2
  unhealthy_threshold = 3

  tcp_health_check {
    port = var.health_check_port
  }
}

# Unmanaged instance groups, one per NVA zone. The "network" selects which NIC
# of the multi-NIC VM is the backend of each ILB.
resource "google_compute_instance_group" "trust_nva1" {
  name      = "${var.name_prefix}-trust-nva-1"
  zone      = var.zone_nva1
  network   = google_compute_network.trust.id
  instances = [google_compute_instance.nva1.self_link]
}

resource "google_compute_instance_group" "trust_nva2" {
  name      = "${var.name_prefix}-trust-nva-2"
  zone      = var.zone_nva2
  network   = google_compute_network.trust.id
  instances = [google_compute_instance.nva2.self_link]
}

resource "google_compute_instance_group" "untrust_nva1" {
  name      = "${var.name_prefix}-untrust-nva-1"
  zone      = var.zone_nva1
  network   = google_compute_network.untrust.id
  instances = [google_compute_instance.nva1.self_link]
}

resource "google_compute_instance_group" "untrust_nva2" {
  name      = "${var.name_prefix}-untrust-nva-2"
  zone      = var.zone_nva2
  network   = google_compute_network.untrust.id
  instances = [google_compute_instance.nva2.self_link]
}

# ---------------------------------------------------------------- Forward ILB
resource "google_compute_region_backend_service" "forward" {
  name                  = "fw-trust-ilb-backend"
  region                = var.region
  load_balancing_scheme = "INTERNAL"
  protocol              = "TCP"
  network               = google_compute_network.trust.id
  session_affinity      = var.session_affinity
  health_checks         = [google_compute_health_check.nva.id]

  backend {
    group          = google_compute_instance_group.trust_nva1.self_link
    balancing_mode = "CONNECTION"
  }

  backend {
    group          = google_compute_instance_group.trust_nva2.self_link
    balancing_mode = "CONNECTION"
  }
}

resource "google_compute_forwarding_rule" "forward" {
  name                  = "fw-trust-ilb"
  region                = var.region
  load_balancing_scheme = "INTERNAL"
  backend_service       = google_compute_region_backend_service.forward.id
  network               = google_compute_network.trust.id
  subnetwork            = google_compute_subnetwork.trust.id
  ip_address            = var.forward_ilb_ip
  ip_protocol           = "TCP"
  all_ports             = true
  allow_global_access   = var.allow_global_access
}

# ---------------------------------------------------------------- Return ILB
resource "google_compute_region_backend_service" "return" {
  name                  = "fw-untrust-ilb-backend"
  region                = var.region
  load_balancing_scheme = "INTERNAL"
  protocol              = "TCP"
  network               = google_compute_network.untrust.id
  session_affinity      = var.session_affinity
  health_checks         = [google_compute_health_check.nva.id]

  backend {
    group          = google_compute_instance_group.untrust_nva1.self_link
    balancing_mode = "CONNECTION"
  }

  backend {
    group          = google_compute_instance_group.untrust_nva2.self_link
    balancing_mode = "CONNECTION"
  }
}

resource "google_compute_forwarding_rule" "return" {
  name                  = "fw-untrust-ilb"
  region                = var.region
  load_balancing_scheme = "INTERNAL"
  backend_service       = google_compute_region_backend_service.return.id
  network               = google_compute_network.untrust.id
  subnetwork            = google_compute_subnetwork.untrust.id
  ip_address            = var.return_ilb_ip
  ip_protocol           = "TCP"
  all_ports             = true
  allow_global_access   = var.allow_global_access
}

# ---------------------------------------------------------------------------
# Custom static routes with next hop = ILB forwarding rule (--next-hop-ilb)
# Created in the HUB VPCs and exported to the spokes by VPC peering
# (video: spokes are "peered to Hub ... (imports custom routes)").
# ---------------------------------------------------------------------------

# Trust VPC: 10.20.0.0/16 -> Forward ILB 10.0.1.50 (exported to Spoke A)
resource "google_compute_route" "trust_to_spoke_b" {
  name         = "hub-trust-to-spoke-b-via-forward-ilb"
  network      = google_compute_network.trust.id
  dest_range   = var.spoke_b_cidr
  priority     = var.route_priority
  next_hop_ilb = google_compute_forwarding_rule.forward.id
  description  = "Spoke A -> Spoke B: send to the Forward ILB (backends NVA-1/NVA-2 nic0)"
}

# Untrust VPC: 10.10.0.0/16 -> Return ILB 10.0.2.50 (exported to Spoke B)
resource "google_compute_route" "untrust_to_spoke_a" {
  name         = "hub-untrust-to-spoke-a-via-return-ilb"
  network      = google_compute_network.untrust.id
  dest_range   = var.spoke_a_cidr
  priority     = var.route_priority
  next_hop_ilb = google_compute_forwarding_rule.return.id
  description  = "Spoke B -> Spoke A: send to the Return ILB (backends NVA-1/NVA-2 nic1)"
}
