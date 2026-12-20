# ---------------------------------------------------------------------------
# Edge spoke 1: Project A, Spoke VPC A, Region A (us-central1)
# ---------------------------------------------------------------------------
resource "google_compute_network" "spoke_a" {
  provider                = google.project_a
  name                    = "${var.name_prefix}-spoke-vpc-a"
  auto_create_subnetworks = false
  routing_mode            = "GLOBAL"

  depends_on = [google_project_service.project_a]
}

resource "google_compute_subnetwork" "spoke_a" {
  provider      = google.project_a
  name          = "${var.name_prefix}-spoke-a-${var.region_a}"
  region        = var.region_a
  network       = google_compute_network.spoke_a.id
  ip_cidr_range = var.spoke_a_subnet_cidr
}

resource "google_network_connectivity_spoke" "spoke_a" {
  provider    = google.project_a
  name        = "${var.name_prefix}-spoke-a-edge"
  location    = "global"
  project     = var.project_a_id
  hub         = google_network_connectivity_hub.star.id
  group       = google_network_connectivity_group.edge.id
  description = "Project A / Spoke VPC A (edge)"

  linked_vpc_network {
    uri = google_compute_network.spoke_a.self_link
  }
}

# ---------------------------------------------------------------------------
# Edge spoke 2: Project C, Spoke VPC C, Region B (us-east1)
# ---------------------------------------------------------------------------
resource "google_compute_network" "spoke_c" {
  provider                = google.project_c
  name                    = "${var.name_prefix}-spoke-vpc-c"
  auto_create_subnetworks = false
  routing_mode            = "GLOBAL"

  depends_on = [google_project_service.project_c]
}

resource "google_compute_subnetwork" "spoke_c" {
  provider      = google.project_c
  name          = "${var.name_prefix}-spoke-c-${var.region_b}"
  region        = var.region_b
  network       = google_compute_network.spoke_c.id
  ip_cidr_range = var.spoke_c_subnet_cidr
}

resource "google_network_connectivity_spoke" "spoke_c" {
  provider    = google.project_c
  name        = "${var.name_prefix}-spoke-c-edge"
  location    = "global"
  project     = var.project_c_id
  hub         = google_network_connectivity_hub.star.id
  group       = google_network_connectivity_group.edge.id
  description = "Project C / Spoke VPC C (edge)"

  linked_vpc_network {
    uri = google_compute_network.spoke_c.self_link
  }
}

