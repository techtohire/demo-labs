# ---------------------------------------------------------------------------
# Unmanaged Instance Groups (one per NVA zone)
# Both the Trust ILB and the Untrust External NLB point at these two IGs.
# ---------------------------------------------------------------------------
resource "google_compute_instance_group" "nva1" {
  name      = "ig-nva-1-${var.zone_nva1}"
  zone      = var.zone_nva1
  network   = google_compute_network.untrust.id
  instances = [google_compute_instance.nva1.self_link]
}

resource "google_compute_instance_group" "nva2" {
  name      = "ig-nva-2-${var.zone_nva2}"
  zone      = var.zone_nva2
  network   = google_compute_network.untrust.id
  instances = [google_compute_instance.nva2.self_link]
}

# ---------------------------------------------------------------------------
# Regional TCP Health Check (probed on port 8080)
# Stopping nva-health on NVA-1 drains it from BOTH the Trust ILB and the
# Untrust External NLB automatically.
# ---------------------------------------------------------------------------
resource "google_compute_region_health_check" "nva" {
  name                = "${var.name_prefix}-nva-hc"
  region              = var.region
  check_interval_sec  = 5
  timeout_sec         = 5
  healthy_threshold   = 2
  unhealthy_threshold = 2

  tcp_health_check {
    port = var.health_check_port
  }
}

# ===========================================================================
# 1. TRUST INTERNAL PASSTHROUGH NLB (Private VPC-to-VPC & Default Egress/Return)
#    Lives in Hub Trust VPC (10.0.1.0/24), VIP = 10.0.1.50
#    Targets NVA nic1 (Trust).
#    ALL private spokes (Spoke A & Spoke B) use this single Trust ILB.
# ===========================================================================
resource "google_compute_region_backend_service" "trust_ilb" {
  name                  = "fw-trust-ilb-backend"
  region                = var.region
  protocol              = "UNSPECIFIED"
  load_balancing_scheme = "INTERNAL"
  network               = google_compute_network.trust.id
  health_checks         = [google_compute_region_health_check.nva.id]

  backend {
    group    = google_compute_instance_group.nva1.id
    failover = false
  }

  backend {
    group    = google_compute_instance_group.nva2.id
    failover = var.nva_ha_mode == "active_standby"
  }

  dynamic "failover_policy" {
    for_each = var.nva_ha_mode == "active_standby" ? [1] : []
    content {
      disable_connection_drain_on_failover = true
      drop_traffic_if_unhealthy            = false
      failover_ratio                       = 0.0
    }
  }
}

resource "google_compute_forwarding_rule" "trust_ilb" {
  name                  = "fw-trust-ilb"
  region                = var.region
  load_balancing_scheme = "INTERNAL"
  backend_service       = google_compute_region_backend_service.trust_ilb.id
  network               = google_compute_network.trust.id
  subnetwork            = google_compute_subnetwork.trust.id
  ip_address            = var.trust_ilb_ip
  ip_protocol           = "L3_DEFAULT"
  all_ports             = true
  allow_global_access   = var.allow_global_access
}

# ===========================================================================
# 2. UNTRUST EXTERNAL PASSTHROUGH NLB (Internet Ingress ONLY)
#    Lives on the Internet-facing Untrust side (targets NVA nic0).
#    Private spokes NEVER attach to Untrust!
# ===========================================================================
resource "google_compute_address" "untrust_ext_lb" {
  name         = "fw-untrust-ext-nlb-ip"
  region       = var.region
  address_type = "EXTERNAL"
  network_tier = "PREMIUM"
}

resource "google_compute_region_backend_service" "untrust_ext_nlb" {
  name                  = "fw-untrust-ext-nlb-backend"
  region                = var.region
  protocol              = "UNSPECIFIED"
  load_balancing_scheme = "EXTERNAL"
  health_checks         = [google_compute_region_health_check.nva.id]

  backend {
    group    = google_compute_instance_group.nva1.id
    failover = false
  }

  backend {
    group    = google_compute_instance_group.nva2.id
    failover = var.nva_ha_mode == "active_standby"
  }

  dynamic "failover_policy" {
    for_each = var.nva_ha_mode == "active_standby" ? [1] : []
    content {
      disable_connection_drain_on_failover = true
      drop_traffic_if_unhealthy            = false
      failover_ratio                       = 0.0
    }
  }
}

resource "google_compute_forwarding_rule" "untrust_ext_nlb" {
  name                  = "fw-untrust-ext-nlb"
  region                = var.region
  load_balancing_scheme = "EXTERNAL"
  backend_service       = google_compute_region_backend_service.untrust_ext_nlb.id
  ip_address            = google_compute_address.untrust_ext_lb.address
  ip_protocol           = "L3_DEFAULT"
  all_ports             = true
  network_tier          = "PREMIUM"
}

# ===========================================================================
# 3. CUSTOM STATIC ROUTES IN HUB TRUST VPC (Exported to Spoke A & Spoke B)
#
#    - 10.10.0.0/16 -> Trust ILB 10.0.1.50 (Spoke B reaches Spoke A via Trust ILB;
#      inside Hub Trust VPC, the /24 peered subnet route 10.10.1.0/24 is more
#      specific and delivers directly to Spoke A without looping!)
#    - 10.20.0.0/16 -> Trust ILB 10.0.1.50 (Spoke A reaches Spoke B via Trust ILB;
#      inside Hub Trust VPC, the /24 peered subnet route 10.20.1.0/24 delivers to Spoke B!)
#    - 0.0.0.0/0    -> Trust ILB 10.0.1.50 (priority 100 beats default IGW 1000:
#      sends Internet egress AND Internet ingress return traffic to the Trust ILB)
# ===========================================================================
resource "google_compute_route" "trust_to_spoke_a" {
  name         = "hub-trust-to-spoke-a-via-ilb"
  network      = google_compute_network.trust.id
  dest_range   = var.spoke_a_cidr
  priority     = var.route_priority
  next_hop_ilb = google_compute_forwarding_rule.trust_ilb.id
  description  = "Exported to Spoke B: route 10.10.0.0/16 via Trust ILB 10.0.1.50"
}

resource "google_compute_route" "trust_to_spoke_b" {
  name         = "hub-trust-to-spoke-b-via-ilb"
  network      = google_compute_network.trust.id
  dest_range   = var.spoke_b_cidr
  priority     = var.route_priority
  next_hop_ilb = google_compute_forwarding_rule.trust_ilb.id
  description  = "Exported to Spoke A: route 10.20.0.0/16 via Trust ILB 10.0.1.50"
}

resource "google_compute_route" "trust_default_to_ilb" {
  name         = "hub-trust-default-via-ilb"
  network      = google_compute_network.trust.id
  dest_range   = "0.0.0.0/0"
  priority     = var.route_priority
  next_hop_ilb = google_compute_forwarding_rule.trust_ilb.id
  description  = "Exported to all private spokes: default route 0.0.0.0/0 via Trust ILB 10.0.1.50 (Internet egress & ingress return)"
}
