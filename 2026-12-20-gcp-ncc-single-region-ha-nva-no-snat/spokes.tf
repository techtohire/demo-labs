# ---------------------------------------------------------------------------
# Edge spoke 1: Project A, VPC-A, us-central1, 10.10.0.0/16
# ---------------------------------------------------------------------------
resource "google_compute_network" "spoke_a" {
  provider                = google.project_a
  name                    = "vpc-a"
  auto_create_subnetworks = false
  routing_mode            = "GLOBAL"

  depends_on = [google_project_service.project_a]
}

resource "google_compute_subnetwork" "spoke_a" {
  provider      = google.project_a
  name          = "vpc-a-${var.region_a}"
  region        = var.region_a
  network       = google_compute_network.spoke_a.id
  ip_cidr_range = var.spoke_a_subnet_cidr
}

resource "google_network_connectivity_spoke" "spoke_a" {
  provider    = google.project_a
  name        = "${var.name_prefix}-vpc-a-edge"
  location    = "global"
  project     = var.project_a_id
  hub         = google_network_connectivity_hub.star.id
  group       = google_network_connectivity_group.edge.id
  description = "Project A / VPC-A (edge)"

  linked_vpc_network {
    uri = google_compute_network.spoke_a.self_link
  }
}

# ---------------------------------------------------------------------------
# Edge spoke 2: Project B, VPC-B, europe-west1, 10.20.0.0/16
# ---------------------------------------------------------------------------
resource "google_compute_network" "spoke_b" {
  provider                = google.project_b
  name                    = "vpc-b"
  auto_create_subnetworks = false
  routing_mode            = "GLOBAL"

  depends_on = [google_project_service.project_b]
}

resource "google_compute_subnetwork" "spoke_b" {
  provider      = google.project_b
  name          = "vpc-b-${var.region_b}"
  region        = var.region_b
  network       = google_compute_network.spoke_b.id
  ip_cidr_range = var.spoke_b_subnet_cidr
}

resource "google_network_connectivity_spoke" "spoke_b" {
  provider    = google.project_b
  name        = "${var.name_prefix}-vpc-b-edge"
  location    = "global"
  project     = var.project_b_id
  hub         = google_network_connectivity_hub.star.id
  group       = google_network_connectivity_group.edge.id
  description = "Project B / VPC-B (edge)"

  linked_vpc_network {
    uri = google_compute_network.spoke_b.self_link
  }
}
