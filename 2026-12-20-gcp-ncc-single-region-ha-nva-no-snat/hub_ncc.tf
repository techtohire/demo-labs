locals {
  services = [
    "compute.googleapis.com",
    "networkconnectivity.googleapis.com",
    "iap.googleapis.com",
  ]

  # Cross-project spoke projects that the hub groups auto-accept.
  spoke_projects = distinct([var.project_a_id, var.project_b_id])
}

resource "google_project_service" "hub" {
  for_each           = toset(local.services)
  project            = var.hub_project_id
  service            = each.value
  disable_on_destroy = false
}

resource "google_project_service" "project_a" {
  provider           = google.project_a
  for_each           = toset(local.services)
  project            = var.project_a_id
  service            = each.value
  disable_on_destroy = false
}

resource "google_project_service" "project_b" {
  provider           = google.project_b
  for_each           = toset(local.services)
  project            = var.project_b_id
  service            = each.value
  disable_on_destroy = false
}

# ---------------------------------------------------------------------------
# Inspection-VPC (10.100.0.0/16 in the video), us-central1.
# GLOBAL dynamic routing is mandatory: routes learned by the regional Cloud
# Router in us-central1 must be programmed in every region, including VPC-B in
# europe-west1 (see the video's knowledge check).
# ---------------------------------------------------------------------------
resource "google_compute_network" "inspection" {
  name                    = "inspection-vpc"
  auto_create_subnetworks = false
  routing_mode            = "GLOBAL"

  depends_on = [google_project_service.hub]
}

# Firewall data subnet 10.100.1.0/24
resource "google_compute_subnetwork" "data" {
  name                     = "inspection-data-${var.region_hub}"
  region                   = var.region_hub
  network                  = google_compute_network.inspection.id
  ip_cidr_range            = var.inspection_data_subnet_cidr
  private_ip_google_access = true
}

# Management subnet 10.100.2.0/24 and HA sync subnet 10.100.3.0/24.
# With separate_nic_vpcs = true they live in their own VPCs (multi-NIC rule);
# with separate_nic_vpcs = false they are subnets of Inspection-VPC.
resource "google_compute_network" "mgmt" {
  count                   = var.separate_nic_vpcs ? 1 : 0
  name                    = "inspection-mgmt-vpc"
  auto_create_subnetworks = false
  routing_mode            = "GLOBAL"

  depends_on = [google_project_service.hub]
}

resource "google_compute_network" "sync" {
  count                   = var.separate_nic_vpcs ? 1 : 0
  name                    = "inspection-sync-vpc"
  auto_create_subnetworks = false
  routing_mode            = "REGIONAL"

  depends_on = [google_project_service.hub]
}

resource "google_compute_subnetwork" "mgmt" {
  name          = "inspection-mgmt-${var.region_hub}"
  region        = var.region_hub
  network       = var.separate_nic_vpcs ? google_compute_network.mgmt[0].id : google_compute_network.inspection.id
  ip_cidr_range = var.inspection_mgmt_subnet_cidr
}

resource "google_compute_subnetwork" "sync" {
  name          = "inspection-sync-${var.region_hub}"
  region        = var.region_hub
  network       = var.separate_nic_vpcs ? google_compute_network.sync[0].id : google_compute_network.inspection.id
  ip_cidr_range = var.inspection_sync_subnet_cidr
}

# ---------------------------------------------------------------------------
# NCC Star hub. The center and edge spoke groups are created with the hub;
# they are managed here only to auto-accept spokes from Project A and Project B.
# Edge-to-edge connectivity is blocked, so VPC-A <-> VPC-B traffic must traverse
# the center group (Inspection-VPC + Router Appliance NVAs).
# ---------------------------------------------------------------------------
resource "google_network_connectivity_hub" "star" {
  name            = "${var.name_prefix}-star-hub"
  description     = "NCC Star hub: edge VPC spokes A and B inspected by the single-region HA Router Appliance NVA pair"
  preset_topology = "STAR"

  depends_on = [google_project_service.hub]
}

resource "google_network_connectivity_group" "center" {
  hub         = google_network_connectivity_hub.star.id
  name        = "center"
  description = "Center group: Inspection-VPC + Router Appliance NVA spokes (nva-1, nva-2)"

  auto_accept {
    auto_accept_projects = local.spoke_projects
  }
}

resource "google_network_connectivity_group" "edge" {
  hub         = google_network_connectivity_hub.star.id
  name        = "edge"
  description = "Edge group: workload VPC spokes A and B (no edge-to-edge connectivity)"

  auto_accept {
    auto_accept_projects = local.spoke_projects
  }
}

# Inspection-VPC as a center VPC spoke, so it imports the NCC subnet routes of
# spokes A and B. Those subnet routes are preferred over the dynamic routes the
# NVAs advertise for the same prefixes, so packets forwarded by an NVA back into
# Inspection-VPC go on to the destination spoke (no loop).
resource "google_network_connectivity_spoke" "inspection_vpc" {
  name        = "${var.name_prefix}-inspection-vpc-center"
  location    = "global"
  hub         = google_network_connectivity_hub.star.id
  group       = google_network_connectivity_group.center.id
  description = "Inspection-VPC (center)"

  linked_vpc_network {
    uri = google_compute_network.inspection.self_link
  }
}
