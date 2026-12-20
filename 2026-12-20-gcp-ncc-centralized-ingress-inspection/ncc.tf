# ---------------------------------------------------------------------------
# NCC Star hub (preset_topology = STAR).
#   CENTER group: Trust VPC (VPC spoke) + Router Appliance spokes nva-1, nva-2
#   EDGE group  : VPC-A (Project A) and VPC-B (Project B)
# Edge-to-edge connectivity is blocked, so VPC-A <-> VPC-B traffic, and any
# spoke traffic that follows the NCC-learned default route (Pattern 2), is
# forced through the center group, i.e. through the NVA pair.
# ---------------------------------------------------------------------------
resource "google_network_connectivity_hub" "star" {
  name            = "${var.name_prefix}-star-hub"
  description     = "NCC Star hub: centralized internet ingress inspection by the single-region HA NVA pair"
  preset_topology = "STAR"

  depends_on = [google_project_service.hub]
}

resource "google_network_connectivity_group" "center" {
  hub         = google_network_connectivity_hub.star.id
  name        = "center"
  description = "Center group: Trust VPC + Router Appliance NVA spokes (nva-1, nva-2)"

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

# Trust VPC as a center VPC spoke.
resource "google_network_connectivity_spoke" "trust_vpc" {
  name        = "${var.name_prefix}-trust-vpc-center"
  location    = "global"
  hub         = google_network_connectivity_hub.star.id
  group       = google_network_connectivity_group.center.id
  description = "Trust VPC 10.100.0.0/16 (center)"

  linked_vpc_network {
    uri = google_compute_network.trust.self_link
  }
}

# Edge spoke 1: Project A, VPC-A, us-central1, 10.10.0.0/16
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

# Edge spoke 2: Project B, VPC-B, europe-west1, 10.20.0.0/16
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
