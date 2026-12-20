locals {
  # Advertisements per NVA, derived from pinning_strategy (see variables.tf).
  primary_prefixes = [var.spoke_a_cidr, var.spoke_c_cidr]
  backup_prefixes  = var.pinning_strategy == "more_specific" ? [var.backup_summary_prefix] : [var.spoke_a_cidr, var.spoke_c_cidr]
  backup_med       = var.pinning_strategy == "med" ? var.backup_med_pinned : var.primary_med
  backup_prepend   = var.pinning_strategy == "as_path" ? var.backup_as_path_prepend : 0

  # Prefixes each NVA must be able to forward to (installed as static routes via
  # the subnet gateway, which is also what lets FRR originate them in BGP).
  forward_prefixes = [var.spoke_a_cidr, var.spoke_c_cidr]
}

resource "terraform_data" "validate_pinning" {
  lifecycle {
    precondition {
      condition     = var.pinning_strategy != "as_path" || var.bgp_best_path_selection_mode == "STANDARD"
      error_message = "pinning_strategy = as_path only pins across regions when bgp_best_path_selection_mode = STANDARD. In LEGACY mode AS-PATH is ignored across regions; use more_specific or med."
    }
  }
}

# ---------------------------------------------------------------------------
# Regional Cloud Routers in the routing VPC (ASN 64512)
# ---------------------------------------------------------------------------
resource "google_compute_router" "a" {
  name    = "${var.name_prefix}-cr-${var.region_a}"
  region  = var.region_a
  network = google_compute_network.routing.id

  bgp {
    asn            = var.cloud_router_asn
    advertise_mode = "DEFAULT"
  }
}

resource "google_compute_router" "b" {
  name    = "${var.name_prefix}-cr-${var.region_b}"
  region  = var.region_b
  network = google_compute_network.routing.id

  bgp {
    asn            = var.cloud_router_asn
    advertise_mode = "DEFAULT"
  }
}

# ---------------------------------------------------------------------------
# NVA VMs: Debian + FRR, IP forwarding on, SNAT off
# ---------------------------------------------------------------------------
resource "google_compute_instance" "nva_central" {
  name           = "nva-central"
  zone           = var.zone_a
  machine_type   = var.nva_machine_type
  can_ip_forward = true
  tags           = ["nva", "iap-ssh"]

  boot_disk {
    initialize_params {
      image = var.vm_image
    }
  }

  network_interface {
    subnetwork = google_compute_subnetwork.routing_a.id
    network_ip = var.nva_central_ip
  }

  metadata_startup_script = templatefile("${path.module}/templates/nva_startup.sh.tftpl", {
    nva_name         = "NVA-Central"
    role             = "primary"
    local_asn        = var.nva_central_asn
    peer_asn         = var.cloud_router_asn
    peer_ips         = [var.cr_a_if0_ip, var.cr_a_if1_ip]
    advertise        = local.primary_prefixes
    med              = var.primary_med
    prepend          = 0
    forward_prefixes = local.forward_prefixes
    enable_bfd       = var.enable_bfd
    stateful         = var.stateful_inspection
  })

  depends_on = [google_compute_router_nat.routing_a]
}

resource "google_compute_instance" "nva_east" {
  name           = "nva-east"
  zone           = var.zone_b
  machine_type   = var.nva_machine_type
  can_ip_forward = true
  tags           = ["nva", "iap-ssh"]

  boot_disk {
    initialize_params {
      image = var.vm_image
    }
  }

  network_interface {
    subnetwork = google_compute_subnetwork.routing_b.id
    network_ip = var.nva_east_ip
  }

  metadata_startup_script = templatefile("${path.module}/templates/nva_startup.sh.tftpl", {
    nva_name         = "NVA-East"
    role             = "backup"
    local_asn        = var.nva_east_asn
    peer_asn         = var.cloud_router_asn
    peer_ips         = [var.cr_b_if0_ip, var.cr_b_if1_ip]
    advertise        = local.backup_prefixes
    med              = local.backup_med
    prepend          = local.backup_prepend
    forward_prefixes = local.forward_prefixes
    enable_bfd       = var.enable_bfd
    stateful         = var.stateful_inspection
  })

  depends_on = [google_compute_router_nat.routing_b]
}

# ---------------------------------------------------------------------------
# Redundant Router Appliance BGP interfaces + peers (Region A -> NVA-Central)
# ---------------------------------------------------------------------------
resource "google_compute_router_interface" "a0" {
  name               = "if-nva-central-0"
  router             = google_compute_router.a.name
  region             = var.region_a
  subnetwork         = google_compute_subnetwork.routing_a.self_link
  private_ip_address = var.cr_a_if0_ip
}

resource "google_compute_router_interface" "a1" {
  name                = "if-nva-central-1"
  router              = google_compute_router.a.name
  region              = var.region_a
  subnetwork          = google_compute_subnetwork.routing_a.self_link
  private_ip_address  = var.cr_a_if1_ip
  redundant_interface = google_compute_router_interface.a0.name
}

resource "google_compute_router_peer" "a0" {
  name                      = "peer-nva-central-0"
  router                    = google_compute_router.a.name
  region                    = var.region_a
  interface                 = google_compute_router_interface.a0.name
  peer_ip_address           = var.nva_central_ip
  peer_asn                  = var.nva_central_asn
  router_appliance_instance = google_compute_instance.nva_central.self_link

  bfd {
    session_initialization_mode = var.enable_bfd ? "ACTIVE" : "DISABLED"
    min_transmit_interval       = 1000
    min_receive_interval        = 1000
    multiplier                  = 5
  }
}

resource "google_compute_router_peer" "a1" {
  name                      = "peer-nva-central-1"
  router                    = google_compute_router.a.name
  region                    = var.region_a
  interface                 = google_compute_router_interface.a1.name
  peer_ip_address           = var.nva_central_ip
  peer_asn                  = var.nva_central_asn
  router_appliance_instance = google_compute_instance.nva_central.self_link

  bfd {
    session_initialization_mode = var.enable_bfd ? "ACTIVE" : "DISABLED"
    min_transmit_interval       = 1000
    min_receive_interval        = 1000
    multiplier                  = 5
  }
}

# ---------------------------------------------------------------------------
# Redundant Router Appliance BGP interfaces + peers (Region B -> NVA-East)
# ---------------------------------------------------------------------------
resource "google_compute_router_interface" "b0" {
  name               = "if-nva-east-0"
  router             = google_compute_router.b.name
  region             = var.region_b
  subnetwork         = google_compute_subnetwork.routing_b.self_link
  private_ip_address = var.cr_b_if0_ip
}

resource "google_compute_router_interface" "b1" {
  name                = "if-nva-east-1"
  router              = google_compute_router.b.name
  region              = var.region_b
  subnetwork          = google_compute_subnetwork.routing_b.self_link
  private_ip_address  = var.cr_b_if1_ip
  redundant_interface = google_compute_router_interface.b0.name
}

resource "google_compute_router_peer" "b0" {
  name                      = "peer-nva-east-0"
  router                    = google_compute_router.b.name
  region                    = var.region_b
  interface                 = google_compute_router_interface.b0.name
  peer_ip_address           = var.nva_east_ip
  peer_asn                  = var.nva_east_asn
  router_appliance_instance = google_compute_instance.nva_east.self_link

  bfd {
    session_initialization_mode = var.enable_bfd ? "ACTIVE" : "DISABLED"
    min_transmit_interval       = 1000
    min_receive_interval        = 1000
    multiplier                  = 5
  }
}

resource "google_compute_router_peer" "b1" {
  name                      = "peer-nva-east-1"
  router                    = google_compute_router.b.name
  region                    = var.region_b
  interface                 = google_compute_router_interface.b1.name
  peer_ip_address           = var.nva_east_ip
  peer_asn                  = var.nva_east_asn
  router_appliance_instance = google_compute_instance.nva_east.self_link

  bfd {
    session_initialization_mode = var.enable_bfd ? "ACTIVE" : "DISABLED"
    min_transmit_interval       = 1000
    min_receive_interval        = 1000
    multiplier                  = 5
  }
}

# ---------------------------------------------------------------------------
# Router Appliance hybrid spokes in the CENTER group.
# include_import_ranges = ALL_IPV4_RANGES lets the NVAs learn the spoke subnet
# routes from the Cloud Routers.
# ---------------------------------------------------------------------------
resource "google_network_connectivity_spoke" "ra_central" {
  name        = "${var.name_prefix}-ra-nva-central"
  location    = var.region_a
  hub         = google_network_connectivity_hub.star.id
  group       = google_network_connectivity_group.center.id
  description = "Router Appliance spoke: NVA-Central (primary inspector)"

  linked_router_appliance_instances {
    instances {
      virtual_machine = google_compute_instance.nva_central.self_link
      ip_address      = var.nva_central_ip
    }
    site_to_site_data_transfer = false
    include_import_ranges      = ["ALL_IPV4_RANGES"]
  }

  depends_on = [
    google_compute_router_peer.a0,
    google_compute_router_peer.a1,
    google_network_connectivity_spoke.routing_vpc,
  ]
}

resource "google_network_connectivity_spoke" "ra_east" {
  name        = "${var.name_prefix}-ra-nva-east"
  location    = var.region_b
  hub         = google_network_connectivity_hub.star.id
  group       = google_network_connectivity_group.center.id
  description = "Router Appliance spoke: NVA-East (backup inspector)"

  linked_router_appliance_instances {
    instances {
      virtual_machine = google_compute_instance.nva_east.self_link
      ip_address      = var.nva_east_ip
    }
    site_to_site_data_transfer = false
    include_import_ranges      = ["ALL_IPV4_RANGES"]
  }

  depends_on = [
    google_compute_router_peer.b0,
    google_compute_router_peer.b1,
    google_network_connectivity_spoke.routing_vpc,
  ]
}

# ---------------------------------------------------------------------------
# Cloud NAT: only for outbound package installation on VMs without external
# IPs. It is NOT on the inspection path and the NVAs themselves never SNAT.
# ---------------------------------------------------------------------------
resource "google_compute_router_nat" "routing_a" {
  count                              = var.enable_cloud_nat ? 1 : 0
  name                               = "${var.name_prefix}-nat-${var.region_a}"
  router                             = google_compute_router.a.name
  region                             = var.region_a
  nat_ip_allocate_option             = "AUTO_ONLY"
  source_subnetwork_ip_ranges_to_nat = "ALL_SUBNETWORKS_ALL_IP_RANGES"
}

resource "google_compute_router_nat" "routing_b" {
  count                              = var.enable_cloud_nat ? 1 : 0
  name                               = "${var.name_prefix}-nat-${var.region_b}"
  router                             = google_compute_router.b.name
  region                             = var.region_b
  nat_ip_allocate_option             = "AUTO_ONLY"
  source_subnetwork_ip_ranges_to_nat = "ALL_SUBNETWORKS_ALL_IP_RANGES"
}

# ---------------------------------------------------------------------------
# Routing VPC firewall rules
# ---------------------------------------------------------------------------
resource "google_compute_firewall" "routing_iap_ssh" {
  name          = "${var.name_prefix}-routing-iap-ssh"
  network       = google_compute_network.routing.id
  direction     = "INGRESS"
  source_ranges = ["35.235.240.0/20"]
  target_tags   = ["iap-ssh"]

  allow {
    protocol = "tcp"
    ports    = ["22"]
  }
}

# BGP (TCP 179) and BFD (UDP 3784/3785) between Cloud Router interfaces and NVAs
resource "google_compute_firewall" "routing_bgp" {
  name          = "${var.name_prefix}-routing-bgp-bfd"
  network       = google_compute_network.routing.id
  direction     = "INGRESS"
  source_ranges = [var.routing_subnet_a_cidr, var.routing_subnet_b_cidr]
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
resource "google_compute_firewall" "routing_inspect" {
  name          = "${var.name_prefix}-routing-inspect"
  network       = google_compute_network.routing.id
  direction     = "INGRESS"
  source_ranges = [var.spoke_a_cidr, var.spoke_c_cidr]
  target_tags   = ["nva"]

  allow {
    protocol = "all"
  }
}

