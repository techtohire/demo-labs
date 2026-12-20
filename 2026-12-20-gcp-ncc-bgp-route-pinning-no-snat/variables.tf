variable "hub_project_id" {
  description = "Project that owns the NCC Star hub, the routing VPC, the Cloud Routers and both NVA VMs."
  type        = string
}

variable "project_a_id" {
  description = "Project A: edge spoke VPC A (Region A)."
  type        = string
}

variable "project_c_id" {
  description = "Project C: edge spoke VPC C (Region B). The video calls the second spoke Project C."
  type        = string
}

variable "name_prefix" {
  description = "Prefix for resource names."
  type        = string
  default     = "ncc-pin"
}

variable "region_a" {
  description = "Region A: primary inspector NVA-Central and Workload VM A."
  type        = string
  default     = "us-central1"
}

variable "region_b" {
  description = "Region B: backup inspector NVA-East and Workload VM C."
  type        = string
  default     = "us-east1"
}

variable "zone_a" {
  type    = string
  default = "us-central1-a"
}

variable "zone_b" {
  type    = string
  default = "us-east1-b"
}

# ---------------------------------------------------------------- addressing
variable "spoke_a_cidr" {
  description = "Spoke VPC A CIDR (video: 10.10.0.0/16)."
  type        = string
  default     = "10.10.0.0/16"
}

variable "spoke_a_subnet_cidr" {
  type    = string
  default = "10.10.1.0/24"
}

variable "vm_a_ip" {
  description = "Workload VM A internal IP (video: 10.10.1.10)."
  type        = string
  default     = "10.10.1.10"
}

variable "spoke_c_cidr" {
  description = "Spoke VPC C CIDR (video: 10.30.0.0/16)."
  type        = string
  default     = "10.30.0.0/16"
}

variable "spoke_c_subnet_cidr" {
  type    = string
  default = "10.30.1.0/24"
}

variable "vm_c_ip" {
  description = "Workload VM C internal IP (video: 10.30.1.20)."
  type        = string
  default     = "10.30.1.20"
}

variable "routing_subnet_a_cidr" {
  description = "Routing VPC subnet in Region A that hosts NVA-Central. Must not overlap the spoke CIDRs or the backup summary."
  type        = string
  default     = "192.168.10.0/24"
}

variable "routing_subnet_b_cidr" {
  description = "Routing VPC subnet in Region B that hosts NVA-East."
  type        = string
  default     = "192.168.20.0/24"
}

variable "nva_central_ip" {
  type    = string
  default = "192.168.10.2"
}

variable "nva_east_ip" {
  type    = string
  default = "192.168.20.2"
}

variable "cr_a_if0_ip" {
  description = "Cloud Router A redundant interface 0 IP (same subnet as NVA-Central)."
  type        = string
  default     = "192.168.10.3"
}

variable "cr_a_if1_ip" {
  type    = string
  default = "192.168.10.4"
}

variable "cr_b_if0_ip" {
  type    = string
  default = "192.168.20.3"
}

variable "cr_b_if1_ip" {
  type    = string
  default = "192.168.20.4"
}

# ---------------------------------------------------------------- BGP
variable "cloud_router_asn" {
  description = "Cloud Router ASN in the routing VPC (video: 64512)."
  type        = number
  default     = 64512
}

variable "nva_central_asn" {
  description = "NVA-Central ASN (video: 65001)."
  type        = number
  default     = 65001
}

variable "nva_east_asn" {
  description = "NVA-East ASN (video: 65002)."
  type        = number
  default     = 65002
}

variable "bgp_best_path_selection_mode" {
  description = "Best path selection mode of the single routing VPC: LEGACY (GCP default) or STANDARD (RFC 4271). AS-PATH prepending only works across regions in STANDARD mode."
  type        = string
  default     = "LEGACY"

  validation {
    condition     = contains(["LEGACY", "STANDARD"], var.bgp_best_path_selection_mode)
    error_message = "bgp_best_path_selection_mode must be LEGACY or STANDARD."
  }
}

variable "pinning_strategy" {
  description = <<-EOT
    Route pinning technique applied on the NVAs:
      more_specific : Technique 1 - NVA-Central advertises the /16 specifics, NVA-East advertises the backup summary (works in LEGACY and STANDARD).
      med           : Technique 2A - equal /16 prefixes, NVA-Central MED 100, NVA-East MED 1000 (works in LEGACY and STANDARD).
      as_path       : Technique 2B - equal /16 prefixes and MED, NVA-East prepends its ASN (STANDARD mode only).
      none          : Problem state from the video - both NVAs advertise the /16s with equal MED (asymmetric, TCP breaks without SNAT).
  EOT
  type        = string
  default     = "more_specific"

  validation {
    condition     = contains(["more_specific", "med", "as_path", "none"], var.pinning_strategy)
    error_message = "pinning_strategy must be one of more_specific, med, as_path, none."
  }
}

variable "backup_summary_prefix" {
  description = "Summary advertised by backup NVA-East in the more_specific strategy (video: 10.0.0.0/12, covers 10.0.0.0 - 10.15.255.255)."
  type        = string
  default     = "10.0.0.0/12"
}

variable "primary_med" {
  description = "MED advertised by primary NVA-Central (video: 100)."
  type        = number
  default     = 100
}

variable "backup_med_pinned" {
  description = "MED advertised by backup NVA-East in the med strategy (video: 1000). Must be greater than primary_med + inter-region cost (233)."
  type        = number
  default     = 1000
}

variable "backup_as_path_prepend" {
  description = "Extra prepends of its own ASN by NVA-East in the as_path strategy (2 => AS-PATH 65002 65002 65002, length 3)."
  type        = number
  default     = 2
}

variable "enable_bfd" {
  description = "Enable BFD on the Router Appliance BGP sessions for fast failover detection."
  type        = bool
  default     = true
}

variable "enable_cloud_nat" {
  description = "Cloud NAT for outbound package installs (FRR, tcpdump) on VMs without external IPs. Does not affect east-west inspection traffic."
  type        = bool
  default     = true
}

variable "stateful_inspection" {
  description = "Make the NVAs behave like stateful firewalls: drop forwarded packets that belong to no known connection (INVALID), so asymmetric return traffic is dropped exactly as in the video."
  type        = bool
  default     = true
}

variable "nva_machine_type" {
  type    = string
  default = "e2-medium"
}

variable "workload_machine_type" {
  type    = string
  default = "e2-small"
}

variable "vm_image" {
  type    = string
  default = "debian-cloud/debian-12"
}

