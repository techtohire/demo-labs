variable "project_id" {
  description = "GCP Project ID for the NCC & Cloud Router BGP architecture."
  type        = string
  default     = "nettech-prod-network"
}

variable "primary_region" {
  description = "Primary GCP region hosting Cloud Router and App Spoke subnet."
  type        = string
  default     = "us-central1"
}

variable "secondary_region" {
  description = "Secondary GCP region for Global Dynamic Routing failover."
  type        = string
  default     = "us-east1"
}

variable "cloud_router_asn" {
  description = "Private BGP ASN for the HA VPN Cloud Router."
  type        = number
  default     = 65001
}
