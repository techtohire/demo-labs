locals {
  # Both NVAs advertise the two edge spoke prefixes; only the MED differs by HA mode.
  advertised_prefixes = [var.spoke_a_cidr, var.spoke_b_cidr]
  nva1_med            = var.active_med
  nva2_med            = var.ha_mode == "active_active_ecmp" ? var.active_med : var.standby_med

  # conntrackd session sync only works across the dedicated HA sync NIC.
  enable_sync = var.ha_mode == "active_active_ecmp" && var.separate_nic_vpcs

  mgmt_network = var.separate_nic_vpcs ? google_compute_network.mgmt[0].id : null
  sync_network = var.separate_nic_vpcs ? google_compute_network.sync[0].id : null
}

resource "terraform_data" "validate_ha" {
  lifecycle {
    precondition {
      condition     = var.ha_mode != "active_standby_med" || var.standby_med > var.active_med
      error_message = "In active_standby_med mode standby_med must be greater than active_med (video: 100 vs 200)."
    }
  }
}

# ---------------------------------------------------------------------------
# Regional HA Cloud Router in Inspection-VPC, us-central1
# ---------------------------------------------------------------------------
resource "google_compute_router" "inspection" {
  name    = "inspection-cr-${var.region_hub}"
  region  = var.region_hub
  network = google_compute_network.inspection.id

  bgp {
    asn            = var.cloud_router_asn
    advertise_mode = "DEFAULT"
  }
}

# ---------------------------------------------------------------------------
# NVA VMs: Debian + FRR, IP forwarding on, SNAT off, stateful forwarding
#   nic0 data  10.100.1.11 / 10.100.1.12  (Inspection-VPC, BGP + inspection)
#   nic1 mgmt  10.100.2.11 / 10.100.2.12  (separate_nic_vpcs = true)
#   nic2 sync  10.100.3.11 / 10.100.3.12  (separate_nic_vpcs = true)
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

  network_interface {
    subnetwork = google_compute_subnetwork.data.id
    network_ip = var.nva1_data_ip
  }

  dynamic "network_interface" {
    for_each = var.separate_nic_vpcs ? [1] : []
    content {
      subnetwork = google_compute_subnetwork.mgmt.id
      network_ip = var.nva1_mgmt_ip
    }
  }

  dynamic "network_interface" {
    for_each = var.separate_nic_vpcs ? [1] : []
    content {
      subnetwork = google_compute_subnetwork.sync.id
      network_ip = var.nva1_sync_ip
    }
  }

  metadata_startup_script = templatefile("${path.module}/templates/nva_startup.sh.tftpl", {
    nva_name         = "NVA-1"
    role             = var.ha_mode == "active_active_ecmp" ? "active-ecmp" : "active"
    ha_mode          = var.ha_mode
    local_asn        = var.nva1_asn
    peer_asn         = var.cloud_router_asn
    peer_ips         = [var.cr_if0_ip, var.cr_if1_ip]
    advertise        = local.advertised_prefixes
    med              = local.nva1_med
    forward_prefixes = local.advertised_prefixes
    enable_bfd       = var.enable_bfd
    stateful         = var.stateful_inspection
    enable_sync      = local.enable_sync
    sync_ip          = var.nva1_sync_ip
    sync_peer_ip     = var.nva2_sync_ip
  })

  depends_on = [google_compute_router_nat.inspection]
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
    subnetwork = google_compute_subnetwork.data.id
    network_ip = var.nva2_data_ip
  }

  dynamic "network_interface" {
    for_each = var.separate_nic_vpcs ? [1] : []
    content {
      subnetwork = google_compute_subnetwork.mgmt.id
      network_ip = var.nva2_mgmt_ip
    }
  }

  dynamic "network_interface" {
    for_each = var.separate_nic_vpcs ? [1] : []
    content {
      subnetwork = google_compute_subnetwork.sync.id
      network_ip = var.nva2_sync_ip
    }
  }

  metadata_startup_script = templatefile("${path.module}/templates/nva_startup.sh.tftpl", {
    nva_name         = "NVA-2"
    role             = var.ha_mode == "active_active_ecmp" ? "active-ecmp" : "standby"
    ha_mode          = var.ha_mode
    local_asn        = var.nva2_asn
    peer_asn         = var.cloud_router_asn
    peer_ips         = [var.cr_if0_ip, var.cr_if1_ip]
    advertise        = local.advertised_prefixes
    med              = local.nva2_med
    forward_prefixes = local.advertised_prefixes
    enable_bfd       = var.enable_bfd
    stateful         = var.stateful_inspection
    enable_sync      = local.enable_sync
    sync_ip          = var.nva2_sync_ip
    sync_peer_ip     = var.nva1_sync_ip
  })

  depends_on = [google_compute_router_nat.inspection]
}

# ---------------------------------------------------------------------------
# Redundant Router Appliance BGP interfaces on the regional Cloud Router
# (cr-if0 and cr-if1). Each NVA peers with both, giving 4 BGP sessions.
# ---------------------------------------------------------------------------
resource "google_compute_router_interface" "if0" {
  name               = "cr-if0"
  router             = google_compute_router.inspection.name
  region             = var.region_hub
  subnetwork         = google_compute_subnetwork.data.self_link
  private_ip_address = var.cr_if0_ip
}

resource "google_compute_router_interface" "if1" {
  name                = "cr-if1"
  router              = google_compute_router.inspection.name
  region              = var.region_hub
  subnetwork          = google_compute_subnetwork.data.self_link
  private_ip_address  = var.cr_if1_ip
  redundant_interface = google_compute_router_interface.if0.name
}

locals {
  peers = {
    nva1-if0 = { nva = "nva1", interface = "if0" }
    nva1-if1 = { nva = "nva1", interface = "if1" }
    nva2-if0 = { nva = "nva2", interface = "if0" }
    nva2-if1 = { nva = "nva2", interface = "if1" }
  }
}

resource "google_compute_router_peer" "nva" {
  for_each = local.peers

  name                      = "peer-${each.key}"
  router                    = google_compute_router.inspection.name
  region                    = var.region_hub
  interface                 = each.value.interface == "if0" ? google_compute_router_interface.if0.name : google_compute_router_interface.if1.name
  peer_ip_address           = each.value.nva == "nva1" ? var.nva1_data_ip : var.nva2_data_ip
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
# Router Appliance spokes in the CENTER group.
# include_import_ranges = ALL_IPV4_RANGES lets the NVAs learn the spoke subnet
# routes from the Cloud Router.
# ---------------------------------------------------------------------------
resource "google_network_connectivity_spoke" "ra_nva1" {
  name        = "${var.name_prefix}-ra-nva-1"
  location    = var.region_hub
  hub         = google_network_connectivity_hub.star.id
  group       = google_network_connectivity_group.center.id
  description = "Router Appliance spoke: NVA-1 (us-central1-a)"

  linked_router_appliance_instances {
    instances {
      virtual_machine = google_compute_instance.nva1.self_link
      ip_address      = var.nva1_data_ip
    }
    site_to_site_data_transfer = false
    include_import_ranges      = ["ALL_IPV4_RANGES"]
  }

  depends_on = [
    google_compute_router_peer.nva,
    google_network_connectivity_spoke.inspection_vpc,
  ]
}

resource "google_network_connectivity_spoke" "ra_nva2" {
  name        = "${var.name_prefix}-ra-nva-2"
  location    = var.region_hub
  hub         = google_network_connectivity_hub.star.id
  group       = google_network_connectivity_group.center.id
  description = "Router Appliance spoke: NVA-2 (us-central1-b)"

  linked_router_appliance_instances {
    instances {
      virtual_machine = google_compute_instance.nva2.self_link
      ip_address      = var.nva2_data_ip
    }
    site_to_site_data_transfer = false
    include_import_ranges      = ["ALL_IPV4_RANGES"]
  }

  depends_on = [
    google_compute_router_peer.nva,
    google_network_connectivity_spoke.inspection_vpc,
  ]
}

# ---------------------------------------------------------------------------
# Cloud NAT: only for outbound package installation on VMs without external
# IPs. It is NOT on the inspection path and the NVAs themselves never SNAT.
# ---------------------------------------------------------------------------
resource "google_compute_router_nat" "inspection" {
  count                              = var.enable_cloud_nat ? 1 : 0
  name                               = "inspection-nat-${var.region_hub}"
  router                             = google_compute_router.inspection.name
  region                             = var.region_hub
  nat_ip_allocate_option             = "AUTO_ONLY"
  source_subnetwork_ip_ranges_to_nat = "ALL_SUBNETWORKS_ALL_IP_RANGES"
}

# ---------------------------------------------------------------------------
# Inspection-VPC firewall rules
# ---------------------------------------------------------------------------
resource "google_compute_firewall" "inspection_iap_ssh" {
  name          = "inspection-iap-ssh"
  network       = google_compute_network.inspection.id
  direction     = "INGRESS"
  source_ranges = ["35.235.240.0/20"]
  target_tags   = ["iap-ssh"]

  allow {
    protocol = "tcp"
    ports    = ["22"]
  }
}

# BGP (TCP 179) and BFD (UDP 3784/3785) between Cloud Router interfaces and NVAs
resource "google_compute_firewall" "inspection_bgp" {
  name          = "inspection-bgp-bfd"
  network       = google_compute_network.inspection.id
  direction     = "INGRESS"
  source_ranges = [var.inspection_data_subnet_cidr]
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

# Inspection traffic: packets from the spokes arrive at the NVA as the next hop
resource "google_compute_firewall" "inspection_inspect" {
  name          = "inspection-from-spokes"
  network       = google_compute_network.inspection.id
  direction     = "INGRESS"
  source_ranges = [var.spoke_a_cidr, var.spoke_b_cidr]
  target_tags   = ["nva"]

  allow {
    protocol = "all"
  }
}

# ---------------------------------------------------------------------------
# Management and HA sync VPC firewall rules (separate_nic_vpcs = true)
# ---------------------------------------------------------------------------
resource "google_compute_firewall" "mgmt_iap_ssh" {
  count         = var.separate_nic_vpcs ? 1 : 0
  name          = "inspection-mgmt-iap-ssh"
  network       = local.mgmt_network
  direction     = "INGRESS"
  source_ranges = ["35.235.240.0/20"]

  allow {
    protocol = "tcp"
    ports    = ["22"]
  }
}

# HA session sync between 10.100.3.11 and 10.100.3.12 (conntrackd uses UDP 3780)
resource "google_compute_firewall" "sync_internal" {
  count         = var.separate_nic_vpcs ? 1 : 0
  name          = "inspection-sync-internal"
  network       = local.sync_network
  direction     = "INGRESS"
  source_ranges = [var.inspection_sync_subnet_cidr]

  allow {
    protocol = "all"
  }
}
