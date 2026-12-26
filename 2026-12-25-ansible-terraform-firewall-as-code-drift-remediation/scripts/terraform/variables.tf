variable "gcp_project_id" {
  type        = string
  description = "Target GCP project ID for VPC firewall policy deployment"
  default     = "prod-netsec-demo"
}

variable "gcp_region" {
  type        = string
  description = "Primary GCP region"
  default     = "us-central1"
}

variable "azure_location" {
  type        = string
  description = "Primary Azure region for Azure Firewall Policy"
  default     = "eastus2"
}

variable "intent_file" {
  type        = string
  description = "Path to shared YAML firewall intent catalog"
  default     = "../policy/firewall-intent.yaml"
}
