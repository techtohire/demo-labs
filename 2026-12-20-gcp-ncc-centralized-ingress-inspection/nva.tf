locals {
  nva1_med = var.active_med
  nva2_med = local.ecmp ? var.active_med : var.standby_med

  # Prefixes each NVA advertises into NCC over BGP.
  #   snat                  : the Trust VPC subnets (already subnet routes; kept
  #                           explicit so the MED preference is visible)
  #   no_snat_default_route : 0.0.0.0/0, so spoke replies to internet clients
  #                           come back to the NVA pair
  advertised_prefixes = local.no_snat ? ["0.0.0.0/0"] : [var.trust_subnet_a_cidr, var.trust_subnet_b_cidr]

  # Published services resolved to backend IPs.
  published_services = [
    for port in sort(keys(var.service_ports)) : {
      frontend_port = tonumber(port)
      backend_ip    = var.service_ports[port].backend == "a" ? var.vm_a_ip : var.vm_b_ip
      backend_port  = var.service_ports[port].backend_port
    }
  ]
}

resource "terraform_data" "validate_modes" {
  lifecycle {
    precondition {
      condition     = var.ha_mode != "active_standby_med" || var.standby_med > var.active_med
      error_message = "In active_standby_med mode standby_med must be greater than active_med (video: 100 vs 200)."
    }
    precondition {
      condition     = length(var.service_ports) > 0 && length(var.service_ports) <= 5
      error_message = "service_ports must contain between 1 and 5 ports (an External Passthrough NLB forwarding rule accepts up to 5 ports)."
    }
  }
}

# ---------------------------------------------------------------------------
# Cloud Router in the Trust VPC (BGP with both NVAs)
# ---------------------------------------------------------------------------
resource "google_compute_router" "trust" {
  name    = "trust-cr-${var.region_hub}"
  region  = var.region_hub
  network = google_compute_network.trust.id

  bgp {
    asn            = var.cloud_router_asn
    advertise_mode = "DEFAULT"
  }
}

# ---------------------------------------------------------------------------
# Multi-NIC NVA pair: Debian + FRR, IP forwarding on, DNAT (+ Trust-NIC SNAT in
# Pattern 1), acting as a stateful firewall.
#   nic0 untrust : 10.200.1.10 (nva-1) / 10.200.2.10 (nva-2)  - Untrust VPC
#   nic1 trust   : 10.100.1.10 (nva-1) / 10.100.2.10 (nva-2)  - Trust VPC, BGP
#   nic2 sync    : 10.100.3.11 / 10.100.3.12 - Sync VPC (active_active_ecmp only)
# No external IPs; administration is over IAP TCP forwarding.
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

  # nic0 - Untrust VPC
  network_interface {
    subnetwork = google_compute_subnetwork.untrust_a.id
    network_ip = var.nva1_untrust_ip
  }

  # nic1 - Trust VPC
  network_interface {
    subnetwork = google_compute_subnetwork.trust_a.id
    network_ip = var.nva1_trust_ip
  }

  # nic2 - HA sync VPC (ECMP only)
  dynamic "network_interface" {
    for_each = local.ecmp ? [1] : []
    content {
      subnetwork = google_compute_subnetwork.sync[0].id
      network_ip = var.nva1_sync_ip
    }
  }

  metadata_startup_script = templatefile("${path.module}/scripts/nva_startup.sh.tftpl", {
    nva_name          = "NVA-1"
    role              = local.ecmp ? "active-ecmp" : "active"
    ingress_mode      = var.ingress_return_mode
    ha_mode           = var.ha_mode
    untrust_ip        = var.nva1_untrust_ip
    trust_ip          = var.nva1_trust_ip
    external_vip      = google_compute_address.external_vip.address
    services          = local.published_services
    spoke_prefixes    = [var.spoke_a_cidr, var.spoke_b_cidr]
    local_asn         = var.nva1_asn
    peer_asn          = var.cloud_router_asn
    peer_ips          = [var.cr_nva1_if0_ip, var.cr_nva1_if1_ip]
    advertise         = local.advertised_prefixes
    med               = local.nva1_med
    enable_bfd        = var.enable_bfd
    stateful          = var.stateful_inspection
    health_check_port = var.health_check_port
    enable_sync       = local.ecmp
    sync_ip           = var.nva1_sync_ip
    sync_peer_ip      = var.nva2_sync_ip
  })

  depends_on = [google_compute_router_nat.untrust]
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

  # nic0 - Untrust VPC
  network_interface {
    subnetwork = google_compute_subnetwork.untrust_b.id
    network_ip = var.nva2_untrust_ip
  }

  # nic1 - Trust VPC
  network_interface {
    subnetwork = google_compute_subnetwork.trust_b.id
    network_ip = var.nva2_trust_ip
  }

  # nic2 - HA sync VPC (ECMP only)
  dynamic "network_interface" {
    for_each = local.ecmp ? [1] : []
    content {
      subnetwork = google_compute_subnetwork.sync[0].id
      network_ip = var.nva2_sync_ip
    }
  }

  metadata_startup_script = templatefile("${path.module}/scripts/nva_startup.sh.tftpl", {
    nva_name          = "NVA-2"
    role              = local.ecmp ? "active-ecmp" : "standby"
    ingress_mode      = var.ingress_return_mode
    ha_mode           = var.ha_mode
    untrust_ip        = var.nva2_untrust_ip
    trust_ip          = var.nva2_trust_ip
    external_vip      = google_compute_address.external_vip.address
    services          = local.published_services
    spoke_prefixes    = [var.spoke_a_cidr, var.spoke_b_cidr]
    local_asn         = var.nva2_asn
    peer_asn          = var.cloud_router_asn
    peer_ips          = [var.cr_nva2_if0_ip, var.cr_nva2_if1_ip]
    advertise         = local.advertised_prefixes
    med               = local.nva2_med
    enable_bfd        = var.enable_bfd
    stateful          = var.stateful_inspection
    health_check_port = var.health_check_port
    enable_sync       = local.ecmp
    sync_ip           = var.nva2_sync_ip
    sync_peer_ip      = var.nva1_sync_ip
  })

  depends_on = [google_compute_router_nat.untrust]
}

# ---------------------------------------------------------------------------
# Cloud Router BGP interfaces. Each NVA peers with a redundant pair of
# interfaces in its own Trust subnet (4 BGP sessions in total).
# ---------------------------------------------------------------------------
resource "google_compute_router_interface" "nva1_if0" {
  name               = "cr-nva1-if0"
  router             = google_compute_router.trust.name
  region             = var.region_hub
  subnetwork         = google_compute_subnetwork.trust_a.self_link
  private_ip_address = var.cr_nva1_if0_ip
}

resource "google_compute_router_interface" "nva1_if1" {
  name                = "cr-nva1-if1"
  router              = google_compute_router.trust.name
  region              = var.region_hub
  subnetwork          = google_compute_subnetwork.trust_a.self_link
  private_ip_address  = var.cr_nva1_if1_ip
  redundant_interface = google_compute_router_interface.nva1_if0.name
}

resource "google_compute_router_interface" "nva2_if0" {
  name               = "cr-nva2-if0"
  router             = google_compute_router.trust.name
  region             = var.region_hub
  subnetwork         = google_compute_subnetwork.trust_b.self_link
  private_ip_address = var.cr_nva2_if0_ip
}

resource "google_compute_router_interface" "nva2_if1" {
  name                = "cr-nva2-if1"
  router              = google_compute_router.trust.name
  region              = var.region_hub
  subnetwork          = google_compute_subnetwork.trust_b.self_link
  private_ip_address  = var.cr_nva2_if1_ip
  redundant_interface = google_compute_router_interface.nva2_if0.name
}

locals {
  bgp_peers = {
    nva1-if0 = { nva = "nva1", interface = "nva1_if0" }
    nva1-if1 = { nva = "nva1", interface = "nva1_if1" }
    nva2-if0 = { nva = "nva2", interface = "nva2_if0" }
    nva2-if1 = { nva = "nva2", interface = "nva2_if1" }
  }
  bgp_interface_names = {
    nva1_if0 = google_compute_router_interface.nva1_if0.name
    nva1_if1 = google_compute_router_interface.nva1_if1.name
    nva2_if0 = google_compute_router_interface.nva2_if0.name
    nva2_if1 = google_compute_router_interface.nva2_if1.name
  }
}

resource "google_compute_router_peer" "nva" {
  for_each = local.bgp_peers

  name                      = "peer-${each.key}"
  router                    = google_compute_router.trust.name
  region                    = var.region_hub
  interface                 = local.bgp_interface_names[each.value.interface]
  peer_ip_address           = each.value.nva == "nva1" ? var.nva1_trust_ip : var.nva2_trust_ip
  peer_asn                  = each.value.nva == "nva1" ? var.nva1_asn : var.nva2_asn
  router_appliance_instance = each.value.nva == "nva1" ? google_compute_instance.nva1.self_link : google_compute_instance.nva2.self_link

  bfd {
    session_initialization_mode = var.enable_bfd ? "ACTIVE" : "DISABLED"
    min_transmit_interval       = 1000
    min_receive_interval        = 1000
    multiplier                  = 5
  }
}

# ---------------------------------------------------------------------------
# Router Appliance spokes in the CENTER group, bound to the Trust NIC of each
# NVA. include_import_ranges = ALL_IPV4_RANGES lets the NVAs learn NCC routes.
# ---------------------------------------------------------------------------
resource "google_network_connectivity_spoke" "ra_nva1" {
  name        = "${var.name_prefix}-ra-nva-1"
  location    = var.region_hub
  hub         = google_network_connectivity_hub.star.id
  group       = google_network_connectivity_group.center.id
  description = "Router Appliance spoke: NVA-1 trust nic1 (us-central1-a)"

  linked_router_appliance_instances {
    instances {
      virtual_machine = google_compute_instance.nva1.self_link
      ip_address      = var.nva1_trust_ip
    }
    site_to_site_data_transfer = false
    include_import_ranges      = ["ALL_IPV4_RANGES"]
  }

  depends_on = [
    google_compute_router_peer.nva,
    google_network_connectivity_spoke.trust_vpc,
  ]
}

resource "google_network_connectivity_spoke" "ra_nva2" {
  name        = "${var.name_prefix}-ra-nva-2"
  location    = var.region_hub
  hub         = google_network_connectivity_hub.star.id
  group       = google_network_connectivity_group.center.id
  description = "Router Appliance spoke: NVA-2 trust nic1 (us-central1-b)"

  linked_router_appliance_instances {
    instances {
      virtual_machine = google_compute_instance.nva2.self_link
      ip_address      = var.nva2_trust_ip
    }
    site_to_site_data_transfer = false
    include_import_ranges      = ["ALL_IPV4_RANGES"]
  }

  depends_on = [
    google_compute_router_peer.nva,
    google_network_connectivity_spoke.trust_vpc,
  ]
}

# ---------------------------------------------------------------------------
# Cloud NAT on the Untrust VPC: outbound package installs for the NVAs only
# (their nic0 default route goes to the Untrust internet gateway). It does not
# translate ingress traffic; the NVAs do their own DNAT/SNAT.
# ---------------------------------------------------------------------------
resource "google_compute_router" "untrust" {
  count   = var.enable_hub_cloud_nat ? 1 : 0
  name    = "untrust-nat-router"
  region  = var.region_hub
  network = google_compute_network.untrust.id
}

resource "google_compute_router_nat" "untrust" {
  count                              = var.enable_hub_cloud_nat ? 1 : 0
  name                               = "untrust-nat"
  router                             = google_compute_router.untrust[0].name
  region                             = var.region_hub
  nat_ip_allocate_option             = "AUTO_ONLY"
  source_subnetwork_ip_ranges_to_nat = "ALL_SUBNETWORKS_ALL_IP_RANGES"
}

# ---------------------------------------------------------------------------
# Untrust VPC firewall rules
# ---------------------------------------------------------------------------
resource "google_compute_firewall" "untrust_iap_ssh" {
  name          = "untrust-iap-ssh"
  network       = google_compute_network.untrust.id
  direction     = "INGRESS"
  source_ranges = local.iap_range
  target_tags   = ["iap-ssh"]

  allow {
    protocol = "tcp"
    ports    = ["22"]
  }
}

# NLB health checks -> NVA untrust nic0
resource "google_compute_firewall" "untrust_health_checks" {
  name          = "untrust-nlb-health-checks"
  network       = google_compute_network.untrust.id
  direction     = "INGRESS"
  source_ranges = local.health_check_ranges
  target_tags   = ["nva"]

  allow {
    protocol = "tcp"
    ports    = [tostring(var.health_check_port)]
  }
}

# Internet clients -> external VIP, delivered by the passthrough NLB to the NVA
# untrust NIC with the original client source IP. The NVA policy decides what
# is forwarded; this rule only lets the packets reach the NVA.
resource "google_compute_firewall" "untrust_ingress" {
  name          = "untrust-internet-ingress"
  network       = google_compute_network.untrust.id
  direction     = "INGRESS"
  source_ranges = ["0.0.0.0/0"]
  target_tags   = ["nva"]

  allow {
    protocol = "tcp"
    ports    = sort(keys(var.service_ports))
  }
}

# ---------------------------------------------------------------------------
# Trust VPC firewall rules
# ---------------------------------------------------------------------------
resource "google_compute_firewall" "trust_iap_ssh" {
  name          = "trust-iap-ssh"
  network       = google_compute_network.trust.id
  direction     = "INGRESS"
  source_ranges = local.iap_range
  target_tags   = ["iap-ssh"]

  allow {
    protocol = "tcp"
    ports    = ["22"]
  }
}

# BGP (TCP 179) and BFD (UDP 3784/3785) between Cloud Router interfaces and NVAs
resource "google_compute_firewall" "trust_bgp" {
  name          = "trust-bgp-bfd"
  network       = google_compute_network.trust.id
  direction     = "INGRESS"
  source_ranges = [var.trust_subnet_a_cidr, var.trust_subnet_b_cidr]
  target_tags   = ["nva"]

  allow {
    protocol = "tcp"
    ports    = ["179"]
  }

  allow {
    protocol = "udp"
    ports    = ["3784", "3785"]
  }
}

# Spoke replies arriving at the NVA trust NIC as the next hop:
#   Pattern 1: replies to the NVA Trust IP (SNAT address)
#   Pattern 2: replies to internet clients, following the NCC default route
resource "google_compute_firewall" "trust_from_spokes" {
  name          = "trust-from-spokes"
  network       = google_compute_network.trust.id
  direction     = "INGRESS"
  source_ranges = [var.spoke_a_cidr, var.spoke_b_cidr]
  target_tags   = ["nva"]

  allow {
    protocol = "all"
  }
}

# HA session sync between 10.100.3.11 and 10.100.3.12 (conntrackd UDP 3780)
resource "google_compute_firewall" "sync_internal" {
  count         = local.ecmp ? 1 : 0
  name          = "nva-sync-internal"
  network       = google_compute_network.sync[0].id
  direction     = "INGRESS"
  source_ranges = [var.sync_subnet_cidr]

  allow {
    protocol = "all"
  }
}
