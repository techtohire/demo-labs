terraform {
  required_version = ">= 1.6"

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 6.0"
    }
  }
}

# Central inspection project: Untrust VPC + External Passthrough NLB front door,
# Trust VPC, Cloud Router, NCC Star hub and the single-region HA NVA pair
# (nva-1 in us-central1-a, nva-2 in us-central1-b).
provider "google" {
  project = var.hub_project_id
  region  = var.region_hub
}

# Project A: spoke VPC-A in us-central1 with the web VM 10.10.1.10.
provider "google" {
  alias   = "project_a"
  project = var.project_a_id
  region  = var.region_a
}

# Project B: spoke VPC-B in europe-west1 with the web VM 10.20.1.10.
provider "google" {
  alias   = "project_b"
  project = var.project_b_id
  region  = var.region_b
}
