terraform {
  required_version = ">= 1.6"

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = "~> 6.0"
    }
  }
}

# All resources live in one project (lab default):
#   - Spoke-A-VPC (10.10.0.0/16)  -> peered to Hub Trust VPC
#   - Spoke-B-VPC (10.20.0.0/16)  -> peered to Hub Trust VPC
#   - Hub Trust VPC (10.0.1.0/24) -> private inside zone + Trust Internal Passthrough NLB (10.0.1.50)
#   - Hub Untrust VPC (10.0.2.0/24) -> Internet-facing outside zone + External Passthrough NLB + Cloud NAT
#   - Hub Sync VPC (10.0.3.0/24, optional) -> dedicated NVA session-sync link (nic2)
provider "google" {
  project = var.project_id
  region  = var.region
}
