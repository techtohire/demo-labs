terraform {
  required_version = ">= 1.6"

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 6.0"
    }
  }
}

# Hub project: NCC Star hub, routing VPC (GLOBAL dynamic routing), Cloud Routers and both NVAs.
provider "google" {
  project = var.hub_project_id
  region  = var.region_a
}

# Project A: edge VPC spoke A in Region A (us-central1) with Workload VM A.
provider "google" {
  alias   = "project_a"
  project = var.project_a_id
  region  = var.region_a
}

# Project C: edge VPC spoke C in Region B (us-east1) with Workload VM C.
provider "google" {
  alias   = "project_c"
  project = var.project_c_id
  region  = var.region_b
}

