# ---------------------------------------------------------------------------
# APIs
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
# Spoke A VPC - 10.10.0.0/16, subnet 10.10.1.0/24, Workload VM-A 10.10.1.10
# Peered to the hub Trust VPC and imports the hub's custom routes.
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
# Hub Trust VPC - 10.0.1.0/24 (Forward ILB 10.0.1.50, NVA nic0)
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
# Hub Untrust VPC - 10.0.2.0/24 (Return ILB 10.0.2.50, NVA nic1)
# Compute Engine requires each NIC of a VM to attach to a different VPC, so the
# Trust and Untrust sides shown in the video are two VPC networks.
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
# Spoke B VPC - 10.20.0.0/16, subnet 10.20.1.0/24, Server VM-B 10.20.1.20
# Peered to the hub Untrust VPC and imports the hub's custom routes.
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
# VPC Network Peering (hub-and-spoke, as described in the video)
#   Spoke A <-> Trust   : Trust exports custom routes, Spoke A imports them
#   Spoke B <-> Untrust : Untrust exports custom routes, Spoke B imports them
# Peering is not transitive: Spoke A and Spoke B never exchange routes directly,
# so every packet between them must cross the NVA pair.
# ---------------------------------------------------------------------------
resource "google_compute_network_peering" "trust_to_spoke_a" {
  name                 = "hub-trust-to-spoke-a"
  network              = google_compute_network.trust.self_link
  peer_network         = google_compute_network.spoke_a.self_link
  export_custom_routes = true
  import_custom_routes = false
}

resource "google_compute_network_peering" "spoke_a_to_trust" {
  name                 = "spoke-a-to-hub-trust"
  network              = google_compute_network.spoke_a.self_link
  peer_network         = google_compute_network.trust.self_link
  export_custom_routes = false
  import_custom_routes = true

  depends_on = [google_compute_network_peering.trust_to_spoke_a]
}

resource "google_compute_network_peering" "untrust_to_spoke_b" {
  name                 = "hub-untrust-to-spoke-b"
  network              = google_compute_network.untrust.self_link
  peer_network         = google_compute_network.spoke_b.self_link
  export_custom_routes = true
  import_custom_routes = false
}

resource "google_compute_network_peering" "spoke_b_to_untrust" {
  name                 = "spoke-b-to-hub-untrust"
  network              = google_compute_network.spoke_b.self_link
  peer_network         = google_compute_network.untrust.self_link
  export_custom_routes = false
  import_custom_routes = true

  depends_on = [google_compute_network_peering.untrust_to_spoke_b]
}
