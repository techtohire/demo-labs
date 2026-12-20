terraform {
  required_version = ">= 1.6"

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 6.0"
    }
  }
}

# Hub / Inspection project: NCC Star hub, Inspection-VPC (GLOBAL dynamic routing),
# regional HA Cloud Router and the single-region HA NVA pair (nva-1, nva-2).
provider "google" {
  project = var.hub_project_id
  region  = var.region_hub
}

# Project A: edge VPC spoke A (VPC-A) in us-central1 with VM-A.
provider "google" {
  alias   = "project_a"
  project = var.project_a_id
  region  = var.region_a
}

# Project B: edge VPC spoke B (VPC-B) in europe-west1 with VM-B.
provider "google" {
  alias   = "project_b"
  project = var.project_b_id
  region  = var.region_b
}
