locals {
  services = [
    "compute.googleapis.com",
    "networkconnectivity.googleapis.com",
    "iap.googleapis.com",
  ]

  # Cross-project spoke projects that the hub groups auto-accept.
  spoke_projects = distinct([var.project_a_id, var.project_c_id])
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

resource "google_project_service" "project_c" {
  provider           = google.project_c
  for_each           = toset(local.services)
  project            = var.project_c_id
  service            = each.value
  disable_on_destroy = false
}

# ---------------------------------------------------------------------------
# Routing VPC (inspection hub). GLOBAL dynamic routing is mandatory so routes
# learned by the Cloud Router in one region are programmed in the other region.
# ---------------------------------------------------------------------------
resource "google_compute_network" "routing" {
  name                            = "${var.name_prefix}-routing-vpc"
  auto_create_subnetworks         = false
  routing_mode                    = "GLOBAL"
  bgp_best_path_selection_mode    = var.bgp_best_path_selection_mode
  bgp_always_compare_med          = var.bgp_best_path_selection_mode == "STANDARD" ? true : null
  bgp_inter_region_cost           = var.bgp_best_path_selection_mode == "STANDARD" ? "ADD_COST_TO_MED" : null
  delete_default_routes_on_create = false

  depends_on = [google_project_service.hub]
}

resource "google_compute_subnetwork" "routing_a" {
  name                     = "${var.name_prefix}-routing-${var.region_a}"
  region                   = var.region_a
  network                  = google_compute_network.routing.id
  ip_cidr_range            = var.routing_subnet_a_cidr
  private_ip_google_access = true
}

resource "google_compute_subnetwork" "routing_b" {
  name                     = "${var.name_prefix}-routing-${var.region_b}"
  region                   = var.region_b
  network                  = google_compute_network.routing.id
  ip_cidr_range            = var.routing_subnet_b_cidr
  private_ip_google_access = true
}

# ---------------------------------------------------------------------------
# NCC Star hub. The center and edge spoke groups are created with the hub;
# they are managed here only to auto-accept spokes from Project A and Project C.
# ---------------------------------------------------------------------------
resource "google_network_connectivity_hub" "star" {
  name            = "${var.name_prefix}-star-hub"
  description     = "NCC Star hub: edge VPC spokes A and C inspected by center Router Appliance NVAs"
  preset_topology = "STAR"

  depends_on = [google_project_service.hub]
}

resource "google_network_connectivity_group" "center" {
  hub         = google_network_connectivity_hub.star.id
  name        = "center"
  description = "Center group: routing VPC + Router Appliance NVA spokes"

  auto_accept {
    auto_accept_projects = local.spoke_projects
  }
}

resource "google_network_connectivity_group" "edge" {
  hub         = google_network_connectivity_hub.star.id
  name        = "edge"
  description = "Edge group: workload VPC spokes A and C (no edge-to-edge connectivity)"

  auto_accept {
    auto_accept_projects = local.spoke_projects
  }
}

# Routing VPC as a center VPC spoke, so the routing VPC imports the NCC subnet
# routes of spokes A and C. Those subnet routes are preferred over the dynamic
# routes the NVAs advertise for the same prefixes, so packets forwarded by an
# NVA back into the routing VPC go on to the destination spoke (no loop).
resource "google_network_connectivity_spoke" "routing_vpc" {
  name        = "${var.name_prefix}-routing-vpc-center"
  location    = "global"
  hub         = google_network_connectivity_hub.star.id
  group       = google_network_connectivity_group.center.id
  description = "Routing VPC (center)"

  linked_vpc_network {
    uri = google_compute_network.routing.self_link
  }
}

