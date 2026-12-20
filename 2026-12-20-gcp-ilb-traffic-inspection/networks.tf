# ---------------------------------------------------------------------------
# APIs & Zones
# ---------------------------------------------------------------------------
locals {
  services = [
    "compute.googleapis.com",
    "iap.googleapis.com",
  ]

  region_a = var.region_spoke_a != "" ? var.region_spoke_a : var.region
  region_b = var.region_spoke_b != "" ? var.region_spoke_b : var.region
}

resource "google_project_service" "apis" {
  for_each           = toset(local.services)
  project            = var.project_id
  service            = each.value
  disable_on_destroy = false
}

data "google_compute_zones" "a" {
  region     = local.region_a
  depends_on = [google_project_service.apis]
}

data "google_compute_zones" "b" {
  region     = local.region_b
  depends_on = [google_project_service.apis]
}

locals {
  zone_vm_a = var.zone_vm_a != "" ? var.zone_vm_a : data.google_compute_zones.a.names[0]
  zone_vm_b = var.zone_vm_b != "" ? var.zone_vm_b : data.google_compute_zones.b.names[0]
}

# ---------------------------------------------------------------------------
# Private Spoke A VPC - 10.10.0.0/16, subnet 10.10.1.0/24, Workload VM-A 10.10.1.10
# Peered to Hub Trust VPC (NEVER Untrust) and imports Hub Trust custom routes.
# ---------------------------------------------------------------------------
resource "google_compute_network" "spoke_a" {
  name                    = "spoke-a-vpc"
  auto_create_subnetworks = false
  routing_mode            = "GLOBAL"

  depends_on = [google_project_service.apis]
}

resource "google_compute_subnetwork" "spoke_a" {
  name                     = "spoke-a-${local.region_a}"
  region                   = local.region_a
  network                  = google_compute_network.spoke_a.id
  ip_cidr_range            = var.spoke_a_subnet_cidr
  private_ip_google_access = true
}

# ---------------------------------------------------------------------------
# Private Spoke B VPC - 10.20.0.0/16, subnet 10.20.1.0/24, Server VM-B 10.20.1.20
# Also peered to Hub Trust VPC (ALL private VPC-to-VPC spokes stay on Trust!).
# ---------------------------------------------------------------------------
resource "google_compute_network" "spoke_b" {
  name                    = "spoke-b-vpc"
  auto_create_subnetworks = false
  routing_mode            = "GLOBAL"

  depends_on = [google_project_service.apis]
}

resource "google_compute_subnetwork" "spoke_b" {
  name                     = "spoke-b-${local.region_b}"
  region                   = local.region_b
  network                  = google_compute_network.spoke_b.id
  ip_cidr_range            = var.spoke_b_subnet_cidr
  private_ip_google_access = true
}

# ---------------------------------------------------------------------------
# Hub Trust VPC (Inside / Private) - 10.0.1.0/24
# Holds the Trust Internal Passthrough NLB (10.0.1.50) and NVA nic1.
# Both Spoke A and Spoke B peer here.
# ---------------------------------------------------------------------------
resource "google_compute_network" "trust" {
  name                    = "hub-trust-vpc"
  auto_create_subnetworks = false
  routing_mode            = "GLOBAL"

  depends_on = [google_project_service.apis]
}

resource "google_compute_subnetwork" "trust" {
  name                     = "hub-trust-${var.region}"
  region                   = var.region
  network                  = google_compute_network.trust.id
  ip_cidr_range            = var.trust_subnet_cidr
  private_ip_google_access = true
}

# ---------------------------------------------------------------------------
# Hub Untrust VPC (Outside / Internet) - 10.0.2.0/24
# Strictly for Internet ingress (External Passthrough NLB) and Internet egress
# (Cloud NAT). Holds NVA nic0. NO private spokes attach here!
# ---------------------------------------------------------------------------
resource "google_compute_network" "untrust" {
  name                    = "hub-untrust-vpc"
  auto_create_subnetworks = false
  routing_mode            = "GLOBAL"

  depends_on = [google_project_service.apis]
}

resource "google_compute_subnetwork" "untrust" {
  name                     = "hub-untrust-${var.region}"
  region                   = var.region
  network                  = google_compute_network.untrust.id
  ip_cidr_range            = var.untrust_subnet_cidr
  private_ip_google_access = true
}

# ---------------------------------------------------------------------------
# Optional Hub Sync VPC (HA Session Sync) - 10.0.3.0/24
# Holds NVA nic2 when enable_sync_vpc = true (for Active/Active state sync).
# ---------------------------------------------------------------------------
resource "google_compute_network" "sync" {
  count                   = var.enable_sync_vpc ? 1 : 0
  name                    = "hub-sync-vpc"
  auto_create_subnetworks = false
  routing_mode            = "GLOBAL"

  depends_on = [google_project_service.apis]
}

resource "google_compute_subnetwork" "sync" {
  count         = var.enable_sync_vpc ? 1 : 0
  name          = "hub-sync-${var.region}"
  region        = var.region
  network       = google_compute_network.sync[0].id
  ip_cidr_range = var.sync_subnet_cidr
}

# ---------------------------------------------------------------------------
# VPC Peering: BOTH Spoke A and Spoke B <-> Hub Trust VPC
# Hub Trust exports custom next-hop-ilb routes; both spokes import them.
# Because VPC peering is non-transitive, Spoke A and Spoke B do NOT learn
# each other's /24 subnet routes directly; instead they learn Hub Trust's
# custom routes pointing to the Trust ILB (10.0.1.50).
# ---------------------------------------------------------------------------
resource "google_compute_network_peering" "spoke_a_to_trust" {
  name                 = "spoke-a-to-hub-trust"
  network              = google_compute_network.spoke_a.id
  peer_network         = google_compute_network.trust.id
  import_custom_routes = true
  export_custom_routes = false
}

resource "google_compute_network_peering" "trust_to_spoke_a" {
  name                 = "hub-trust-to-spoke-a"
  network              = google_compute_network.trust.id
  peer_network         = google_compute_network.spoke_a.id
  export_custom_routes = true
  import_custom_routes = false
}

resource "google_compute_network_peering" "spoke_b_to_trust" {
  name                 = "spoke-b-to-hub-trust"
  network              = google_compute_network.spoke_b.id
  peer_network         = google_compute_network.trust.id
  import_custom_routes = true
  export_custom_routes = false

  depends_on = [google_compute_network_peering.spoke_a_to_trust]
}

resource "google_compute_network_peering" "trust_to_spoke_b" {
  name                 = "hub-trust-to-spoke-b"
  network              = google_compute_network.trust.id
  peer_network         = google_compute_network.spoke_b.id
  export_custom_routes = true
  import_custom_routes = false

  depends_on = [google_compute_network_peering.trust_to_spoke_a]
}

# ---------------------------------------------------------------------------
# Cloud NAT on Hub Untrust VPC (Internet Egress for NVAs + spoke egress)
# Private spokes egress through Trust ILB -> NVA (nic1 -> nic0) -> Cloud NAT.
# ---------------------------------------------------------------------------
resource "google_compute_router" "untrust" {
  count   = var.enable_untrust_cloud_nat ? 1 : 0
  name    = "hub-untrust-router"
  region  = var.region
  network = google_compute_network.untrust.id
}

resource "google_compute_router_nat" "untrust" {
  count                              = var.enable_untrust_cloud_nat ? 1 : 0
  name                               = "hub-untrust-nat"
  router                             = google_compute_router.untrust[0].name
  region                             = var.region
  nat_ip_allocate_option             = "AUTO_ONLY"
  source_subnetwork_ip_ranges_to_nat = "ALL_SUBNETWORKS_ALL_IP_RANGES"
}

# ---------------------------------------------------------------------------
# Firewall Rules
# ---------------------------------------------------------------------------

# IAP SSH (35.235.240.0/20) for management access without public IPs
resource "google_compute_firewall" "iap_spoke_a" {
  name          = "spoke-a-allow-iap-ssh"
  network       = google_compute_network.spoke_a.name
  source_ranges = ["35.235.240.0/20"]
  target_tags   = ["iap-ssh"]

  allow {
    protocol = "tcp"
    ports    = ["22"]
  }
}

resource "google_compute_firewall" "iap_spoke_b" {
  name          = "spoke-b-allow-iap-ssh"
  network       = google_compute_network.spoke_b.name
  source_ranges = ["35.235.240.0/20"]
  target_tags   = ["iap-ssh"]

  allow {
    protocol = "tcp"
    ports    = ["22"]
  }
}

resource "google_compute_firewall" "iap_untrust" {
  name          = "hub-untrust-allow-iap-ssh"
  network       = google_compute_network.untrust.name
  source_ranges = ["35.235.240.0/20"]
  target_tags   = ["iap-ssh"]

  allow {
    protocol = "tcp"
    ports    = ["22"]
  }
}

# Health checks (Google Cloud prober ranges: 35.191.0.0/16, 130.211.0.0/22)
resource "google_compute_firewall" "hc_trust" {
  name          = "hub-trust-allow-health-checks"
  network       = google_compute_network.trust.name
  source_ranges = ["35.191.0.0/16", "130.211.0.0/22"]
  target_tags   = ["nva"]

  allow {
    protocol = "tcp"
    ports    = [tostring(var.health_check_port)]
  }
}

resource "google_compute_firewall" "hc_untrust" {
  name          = "hub-untrust-allow-health-checks"
  network       = google_compute_network.untrust.name
  source_ranges = ["35.191.0.0/16", "130.211.0.0/22"]
  target_tags   = ["nva"]

  allow {
    protocol = "tcp"
    ports    = [tostring(var.health_check_port)]
  }
}

# Trust VPC: allow all private spoke traffic + Internet ingress traffic transiting NVA nic1
resource "google_compute_firewall" "trust_nva_transit" {
  name          = "hub-trust-allow-nva-transit"
  network       = google_compute_network.trust.name
  source_ranges = ["0.0.0.0/0"]
  target_tags   = ["nva"]

  allow { protocol = "tcp" }
  allow { protocol = "udp" }
  allow { protocol = "icmp" }
}

# Untrust VPC: allow Internet ingress to the External Passthrough NLB backends (nic0)
resource "google_compute_firewall" "untrust_ext_ingress" {
  name          = "hub-untrust-allow-ext-ingress"
  network       = google_compute_network.untrust.name
  source_ranges = var.ingress_allowed_cidrs
  target_tags   = ["nva"]

  allow {
    protocol = "tcp"
    ports    = ["80", "443"]
  }
}

# Spoke A: allow east-west from Spoke B, Trust NVAs, and Internet ingress (preserving client IP)
resource "google_compute_firewall" "spoke_a_allow" {
  name          = "spoke-a-allow-inspected"
  network       = google_compute_network.spoke_a.name
  source_ranges = ["0.0.0.0/0"]
  target_tags   = ["workload"]

  allow {
    protocol = "tcp"
    ports    = ["80", "443", "3389"]
  }
  allow { protocol = "icmp" }
}

# Spoke B: allow east-west from Spoke A and Trust NVAs
resource "google_compute_firewall" "spoke_b_allow" {
  name          = "spoke-b-allow-inspected"
  network       = google_compute_network.spoke_b.name
  source_ranges = [var.spoke_a_cidr, var.trust_subnet_cidr]
  target_tags   = ["workload"]

  allow {
    protocol = "tcp"
    ports    = ["80", "443", "3389"]
  }
  allow { protocol = "icmp" }
}

# Optional Sync VPC: allow NVA-to-NVA session-sync traffic (conntrackd / vendor HA)
resource "google_compute_firewall" "sync_nva" {
  count         = var.enable_sync_vpc ? 1 : 0
  name          = "hub-sync-allow-nva-ha"
  network       = google_compute_network.sync[0].name
  source_ranges = [var.sync_subnet_cidr]
  target_tags   = ["nva"]

  allow { protocol = "tcp" }
  allow { protocol = "udp" }
  allow { protocol = "icmp" }
}
