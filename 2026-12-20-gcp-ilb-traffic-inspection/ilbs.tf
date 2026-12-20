# ---------------------------------------------------------------------------
# Forward ILB (Trust side) - Internal Passthrough Network Load Balancer
# VIP 10.0.1.50, backends NVA-1 nic0 (primary) and NVA-2 nic0 (failover).
# Return ILB (Untrust side)
# VIP 10.0.2.50, backends NVA-1 nic1 (primary) and NVA-2 nic1 (failover).
#
# STATEFUL-SAFE DEFAULT: ACTIVE/STANDBY FAILOVER (nva_ha_mode = "active_standby")
# NVA-1 is the only primary backend of BOTH ILBs and NVA-2 is the failover
# backend of both. While NVA-1 is healthy, the Forward ILB sends every forward
# packet to NVA-1 nic0 and the Return ILB sends every return packet to NVA-1
# nic1, so both directions of every flow are inspected by the same stateful
# NVA, with no SNAT. If NVA-1 fails its health checks, both ILBs fail over to
# NVA-2 together.
#
# Why not Active/Active by default? GCP's 5-tuple hash (session_affinity =
# NONE) is DIRECTIONAL: it hashes (src IP, dst IP, src port, dst port,
# protocol) in packet order. A return packet swaps source and destination, so
# it hashes differently, and two separate ILBs (one per VPC) hash
# independently. With both NVAs active, about half of the return packets land
# on the NVA that has no state for the session, and a stateful NVA drops them.
# Active/Active (nva_ha_mode = "active_active") is therefore only safe if you
# either enable SNAT on the NVAs (replies go straight back to that NVA's NIC
# IP) or synchronize session state between NVA-1 and NVA-2 (conntrackd / FGSP /
# HA3 over a dedicated sync VPC). See the README section
# "Why 2 ILBs & The Asymmetric Routing Caveat (Directional 5-Tuple Hash)".
# ---------------------------------------------------------------------------

locals {
  active_standby = var.nva_ha_mode == "active_standby"
}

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

# Unmanaged instance groups, one per NVA per NIC. In Active/Standby mode the
# NVA-1 groups are the primary backends and the NVA-2 groups are the failover
# backends. The "network" selects which NIC of the multi-NIC VM is the backend
# of each ILB.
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

  # Primary: NVA-1 nic0
  backend {
    group          = google_compute_instance_group.trust_nva1.self_link
    balancing_mode = "CONNECTION"
  }

  # Standby (failover) in Active/Standby mode, second active backend otherwise
  backend {
    group          = google_compute_instance_group.trust_nva2.self_link
    balancing_mode = "CONNECTION"
    failover       = local.active_standby
  }

  # Fail over to NVA-2 only when no primary (NVA-1) VM is healthy
  # (failover_ratio = 0.0); fail back to NVA-1 when it is healthy again.
  dynamic "failover_policy" {
    for_each = local.active_standby ? [1] : []
    content {
      disable_connection_drain_on_failover = true
      drop_traffic_if_unhealthy            = false
      failover_ratio                       = 0.0
    }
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
# Mirrors the Forward ILB: NVA-1 nic1 is primary, NVA-2 nic1 is failover, so
# return traffic reaches the same NVA that inspected the forward direction.
resource "google_compute_region_backend_service" "return" {
  name                  = "fw-untrust-ilb-backend"
  region                = var.region
  load_balancing_scheme = "INTERNAL"
  protocol              = "TCP"
  network               = google_compute_network.untrust.id
  session_affinity      = var.session_affinity
  health_checks         = [google_compute_health_check.nva.id]

  # Primary: NVA-1 nic1
  backend {
    group          = google_compute_instance_group.untrust_nva1.self_link
    balancing_mode = "CONNECTION"
  }

  # Standby (failover) in Active/Standby mode, second active backend otherwise
  backend {
    group          = google_compute_instance_group.untrust_nva2.self_link
    balancing_mode = "CONNECTION"
    failover       = local.active_standby
  }

  dynamic "failover_policy" {
    for_each = local.active_standby ? [1] : []
    content {
      disable_connection_drain_on_failover = true
      drop_traffic_if_unhealthy            = false
      failover_ratio                       = 0.0
    }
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
  description  = "Spoke A -> Spoke B: send to the Forward ILB (NVA-1 nic0 primary, NVA-2 nic0 failover)"
}

# Untrust VPC: 10.10.0.0/16 -> Return ILB 10.0.2.50 (exported to Spoke B)
resource "google_compute_route" "untrust_to_spoke_a" {
  name         = "hub-untrust-to-spoke-a-via-return-ilb"
  network      = google_compute_network.untrust.id
  dest_range   = var.spoke_a_cidr
  priority     = var.route_priority
  next_hop_ilb = google_compute_forwarding_rule.return.id
  description  = "Spoke B -> Spoke A: send to the Return ILB (NVA-1 nic1 primary, NVA-2 nic1 failover)"
}
