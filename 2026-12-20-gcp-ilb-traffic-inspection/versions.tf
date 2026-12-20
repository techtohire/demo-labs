terraform {
  required_version = ">= 1.6"

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 6.0"
    }
  }
}

# All resources live in one project (lab default). The three VPCs are
# Spoke-A-VPC, the hub Trust VPC and hub Untrust VPC, and Spoke-B-VPC.
provider "google" {
  project = var.project_id
  region  = var.region
}
