resource "google_compute_network" "spoke_app" {
  name                    = "vpc-spoke-app"
  auto_create_subnetworks = false
  routing_mode            = "GLOBAL"
}

resource "google_compute_subnetwork" "app_us_central1" {
  name                     = "snet-app-usc1"
  ip_cidr_range            = "10.30.1.0/24"
  region                   = var.primary_region
  network                  = google_compute_network.spoke_app.id
  private_ip_google_access = true
}

resource "google_compute_network" "spoke_data" {
  name                    = "vpc-spoke-data"
  auto_create_subnetworks = false
  routing_mode            = "GLOBAL"
}

resource "google_compute_subnetwork" "data_us_east1" {
  name                     = "snet-data-use1"
  ip_cidr_range            = "10.40.2.0/24"
  region                   = var.secondary_region
  network                  = google_compute_network.spoke_data.id
  private_ip_google_access = true
}

resource "google_network_connectivity_hub" "prod" {
  name        = "ncc-hub-prod-global"
  description = "Global NCC Hub unifying VPC Spokes and Hybrid Interconnect/VPN Spokes"
}

resource "google_network_connectivity_spoke" "vpc_app" {
  name     = "spoke-vpc-app"
  location = "global"
  hub      = google_network_connectivity_hub.prod.id

  linked_vpc_network {
    uri = google_compute_network.spoke_app.self_link
  }
}

resource "google_network_connectivity_spoke" "vpc_data" {
  name     = "spoke-vpc-data"
  location = "global"
  hub      = google_network_connectivity_hub.prod.id

  linked_vpc_network {
    uri = google_compute_network.spoke_data.self_link
  }
}

resource "google_compute_router" "cr_usc1" {
  name    = "cr-usc1-hybrid"
  region  = var.primary_region
  network = google_compute_network.spoke_app.id

  bgp {
    asn               = var.cloud_router_asn
    advertise_mode    = "CUSTOM"
    advertised_groups = ["ALL_SUBNETS"]

    advertised_ip_ranges {
      range       = "199.36.153.8/30"
      description = "Restricted Google APIs VIP range"
    }
  }
}

resource "google_compute_router_nat" "public_egress" {
  name                               = "nat-usc1-public-egress"
  router                             = google_compute_router.cr_usc1.name
  region                             = var.primary_region
  nat_ip_allocate_option             = "AUTO_ONLY"
  source_subnetwork_ip_ranges_to_nat = "ALL_SUBNETWORKS_ALL_IP_RANGES"
  enable_dynamic_port_allocation     = true
  min_ports_per_vm                   = 64
  max_ports_per_vm                   = 2048

  log_config {
    enable = true
    filter = "ERRORS_ONLY"
  }
}

output "ncc_hub_id" {
  value = google_network_connectivity_hub.prod.id
}

output "cloud_router_name" {
  value = google_compute_router.cr_usc1.name
}
