# ---------------------------------------------------------------------------
# Internet front door: External Passthrough Network Load Balancer (Untrust VPC)
# Regional external IP (the external VIP) -> backends = untrust nic0 of nva-1
# and nva-2. Passthrough: the original client source IP and the destination
# (the VIP) are preserved, so the NVA sees client -> VIP and applies DNAT.
#
# Active/Standby in Pattern 2 (no_snat_default_route + active_standby_med):
# spoke replies follow the NCC default route, which prefers NVA-1 (MED 100).
# If the NLB spread inbound connections over both NVAs, connections that landed
# on NVA-2 would get their replies back on NVA-1, which has no session state.
# So in that combination NVA-1 nic0 is the only primary backend and NVA-2 nic0
# is the failover backend: inbound and return both use NVA-1 while it is
# healthy, and both move to NVA-2 together when NVA-1 fails.
#
# Pattern 1 (snat) and active_active_ecmp use both NVAs as active backends:
# Pattern 1 SNATs to the Trust IP of whichever NVA handled the connection, and
# ECMP mode synchronizes session state between the NVAs.
# ---------------------------------------------------------------------------
locals {
  nlb_active_standby = local.no_snat && !local.ecmp
}

resource "google_compute_address" "external_vip" {
  name         = "${var.name_prefix}-external-vip"
  region       = var.region_hub
  address_type = "EXTERNAL"
  address      = var.external_vip_address
}

# TCP probe to the listener started by the NVA startup script on port 8081.
resource "google_compute_region_health_check" "nva" {
  name                = "${var.name_prefix}-nva-hc"
  region              = var.region_hub
  check_interval_sec  = 5
  timeout_sec         = 5
  healthy_threshold   = 2
  unhealthy_threshold = 3

  tcp_health_check {
    port = var.health_check_port
  }
}

# Unmanaged instance groups. "network" selects the untrust NIC (nic0) of each
# multi-NIC NVA as the backend.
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

resource "google_compute_region_backend_service" "external" {
  name                  = "${var.name_prefix}-external-nlb-backend"
  region                = var.region_hub
  load_balancing_scheme = "EXTERNAL"
  protocol              = "TCP"
  health_checks         = [google_compute_region_health_check.nva.id]

  backend {
    group          = google_compute_instance_group.untrust_nva1.self_link
    balancing_mode = "CONNECTION"
  }

  backend {
    group          = google_compute_instance_group.untrust_nva2.self_link
    balancing_mode = "CONNECTION"
    failover       = local.nlb_active_standby
  }

  dynamic "failover_policy" {
    for_each = local.nlb_active_standby ? [1] : []
    content {
      disable_connection_drain_on_failover = true
      drop_traffic_if_unhealthy            = false
      failover_ratio                       = 0.0
    }
  }
}

# TCP forwarding rule for the published service ports (default 80 and 8080).
resource "google_compute_forwarding_rule" "external" {
  name                  = "${var.name_prefix}-external-nlb"
  region                = var.region_hub
  load_balancing_scheme = "EXTERNAL"
  backend_service       = google_compute_region_backend_service.external.id
  ip_address            = google_compute_address.external_vip.id
  ip_protocol           = "TCP"
  ports                 = sort(keys(var.service_ports))
}
