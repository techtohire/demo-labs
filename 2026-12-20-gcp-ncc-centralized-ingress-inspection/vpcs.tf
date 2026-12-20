locals {
  no_snat = var.ingress_return_mode == "no_snat_default_route"
  ecmp    = var.ha_mode == "active_active_ecmp"

  hub_services = [
    "compute.googleapis.com",
    "networkconnectivity.googleapis.com",
    "iap.googleapis.com",
  ]
  spoke_services = concat(local.hub_services, ["dns.googleapis.com"])

  # Cross-project spoke projects that the NCC hub groups auto-accept.
  spoke_projects = distinct([var.project_a_id, var.project_b_id])

  health_check_ranges = ["35.191.0.0/16", "130.211.0.0/22"]
  iap_range           = ["35.235.240.0/20"]
}

resource "google_project_service" "hub" {
  for_each           = toset(local.hub_services)
  project            = var.hub_project_id
  service            = each.value
  disable_on_destroy = false
}

resource "google_project_service" "project_a" {
  provider           = google.project_a
  for_each           = toset(local.spoke_services)
  project            = var.project_a_id
  service            = each.value
  disable_on_destroy = false
}

resource "google_project_service" "project_b" {
  provider           = google.project_b
  for_each           = toset(local.spoke_services)
  project            = var.project_b_id
  service            = each.value
  disable_on_destroy = false
}

# ---------------------------------------------------------------------------
# Untrust VPC 10.200.0.0/16 (internet-facing, us-central1)
# Hosts the untrust nic0 of NVA-1 (10.200.1.10) and NVA-2 (10.200.2.10) and the
# External Passthrough Network Load Balancer front door. NOT attached to NCC.
# ---------------------------------------------------------------------------
resource "google_compute_network" "untrust" {
  name                    = "untrust-vpc"
  auto_create_subnetworks = false
  routing_mode            = "REGIONAL"

  depends_on = [google_project_service.hub]
}

resource "google_compute_subnetwork" "untrust_a" {
  name                     = "untrust-${var.region_hub}-a"
  region                   = var.region_hub
  network                  = google_compute_network.untrust.id
  ip_cidr_range            = var.untrust_subnet_a_cidr
  private_ip_google_access = true
}

resource "google_compute_subnetwork" "untrust_b" {
  name                     = "untrust-${var.region_hub}-b"
  region                   = var.region_hub
  network                  = google_compute_network.untrust.id
  ip_cidr_range            = var.untrust_subnet_b_cidr
  private_ip_google_access = true
}

# ---------------------------------------------------------------------------
# Trust VPC 10.100.0.0/16 (us-central1)
# Hosts the trust nic1 of NVA-1 (10.100.1.10) and NVA-2 (10.100.2.10) and the
# Cloud Router BGP interfaces. Attached to the NCC Star hub CENTER group as a
# VPC spoke, so the Trust VPC imports the NCC subnet routes of VPC-A and VPC-B
# and delivers packets forwarded by an NVA to the destination spoke.
# GLOBAL dynamic routing: routes learned by the Cloud Router in us-central1 are
# programmed in every region, which matters for VPC-B in europe-west1.
# ---------------------------------------------------------------------------
resource "google_compute_network" "trust" {
  name                    = "trust-vpc"
  auto_create_subnetworks = false
  routing_mode            = "GLOBAL"

  depends_on = [google_project_service.hub]
}

resource "google_compute_subnetwork" "trust_a" {
  name                     = "trust-${var.region_hub}-a"
  region                   = var.region_hub
  network                  = google_compute_network.trust.id
  ip_cidr_range            = var.trust_subnet_a_cidr
  private_ip_google_access = true
}

resource "google_compute_subnetwork" "trust_b" {
  name                     = "trust-${var.region_hub}-b"
  region                   = var.region_hub
  network                  = google_compute_network.trust.id
  ip_cidr_range            = var.trust_subnet_b_cidr
  private_ip_google_access = true
}

# ---------------------------------------------------------------------------
# HA session sync VPC (only for active_active_ecmp). Compute Engine requires
# every NIC of a VM to be in a different VPC, so the sync NIC gets its own VPC.
# ---------------------------------------------------------------------------
resource "google_compute_network" "sync" {
  count                   = local.ecmp ? 1 : 0
  name                    = "nva-sync-vpc"
  auto_create_subnetworks = false
  routing_mode            = "REGIONAL"

  depends_on = [google_project_service.hub]
}

resource "google_compute_subnetwork" "sync" {
  count         = local.ecmp ? 1 : 0
  name          = "nva-sync-${var.region_hub}"
  region        = var.region_hub
  network       = google_compute_network.sync[0].id
  ip_cidr_range = var.sync_subnet_cidr
}

# ---------------------------------------------------------------------------
# Spoke VPC-A 10.10.0.0/16 - Project A, us-central1
# ---------------------------------------------------------------------------
resource "google_compute_network" "spoke_a" {
  provider                = google.project_a
  name                    = "vpc-a"
  auto_create_subnetworks = false
  routing_mode            = "GLOBAL"

  # Pattern 2: the system default route (0.0.0.0/0 -> default internet gateway)
  # takes precedence over a default route learned through NCC, so remove it.
  # Pattern 1 keeps it (replies go to the NVA Trust IP via NCC, not via 0.0.0.0/0).
  delete_default_routes_on_create = local.no_snat

  depends_on = [google_project_service.project_a]
}

resource "google_compute_subnetwork" "spoke_a" {
  provider                 = google.project_a
  name                     = "vpc-a-${var.region_a}"
  region                   = var.region_a
  network                  = google_compute_network.spoke_a.id
  ip_cidr_range            = var.spoke_a_subnet_cidr
  private_ip_google_access = true
}

# ---------------------------------------------------------------------------
# Spoke VPC-B 10.20.0.0/16 - Project B, europe-west1
# ---------------------------------------------------------------------------
resource "google_compute_network" "spoke_b" {
  provider                        = google.project_b
  name                            = "vpc-b"
  auto_create_subnetworks         = false
  routing_mode                    = "GLOBAL"
  delete_default_routes_on_create = local.no_snat

  depends_on = [google_project_service.project_b]
}

resource "google_compute_subnetwork" "spoke_b" {
  provider                 = google.project_b
  name                     = "vpc-b-${var.region_b}"
  region                   = var.region_b
  network                  = google_compute_network.spoke_b.id
  ip_cidr_range            = var.spoke_b_subnet_cidr
  private_ip_google_access = true
}
