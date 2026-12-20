variable "hub_project_id" {
  description = "Hub / Inspection project (Project C in the video): NCC Star hub, Inspection-VPC, Cloud Router and both NVA VMs."
  type        = string
}

variable "project_a_id" {
  description = "Project A: edge spoke VPC-A in us-central1."
  type        = string
}

variable "project_b_id" {
  description = "Project B: edge spoke VPC-B in europe-west1."
  type        = string
}

variable "name_prefix" {
  description = "Prefix for resource names."
  type        = string
  default     = "ncc-srha"
}

# ---------------------------------------------------------------- regions
variable "region_hub" {
  description = "Region of the Inspection-VPC, the regional HA Cloud Router and both NVAs (video: us-central1)."
  type        = string
  default     = "us-central1"
}

variable "region_a" {
  description = "Region of VPC-A and VM-A (video: us-central1)."
  type        = string
  default     = "us-central1"
}

variable "region_b" {
  description = "Region of VPC-B and VM-B (video: europe-west1)."
  type        = string
  default     = "europe-west1"
}

variable "zone_nva1" {
  description = "Zone of NVA-1 (video: us-central1-a)."
  type        = string
  default     = "us-central1-a"
}

variable "zone_nva2" {
  description = "Zone of NVA-2 (video: us-central1-b)."
  type        = string
  default     = "us-central1-b"
}

variable "zone_vm_a" {
  type    = string
  default = "us-central1-a"
}

variable "zone_vm_b" {
  type    = string
  default = "europe-west1-b"
}

# ---------------------------------------------------------------- spoke addressing
variable "spoke_a_cidr" {
  description = "VPC-A CIDR (video: 10.10.0.0/16)."
  type        = string
  default     = "10.10.0.0/16"
}

variable "spoke_a_subnet_cidr" {
  description = "VPC-A subnet (video: 10.10.1.0/24)."
  type        = string
  default     = "10.10.1.0/24"
}

variable "vm_a_ip" {
  description = "VM-A internal IP (video: 10.10.1.10)."
  type        = string
  default     = "10.10.1.10"
}

variable "spoke_b_cidr" {
  description = "VPC-B CIDR (video: 10.20.0.0/16)."
  type        = string
  default     = "10.20.0.0/16"
}

variable "spoke_b_subnet_cidr" {
  description = "VPC-B subnet (video: 10.20.1.0/24)."
  type        = string
  default     = "10.20.1.0/24"
}

variable "vm_b_ip" {
  description = "VM-B internal IP (video: 10.20.1.10)."
  type        = string
  default     = "10.20.1.10"
}

# ---------------------------------------------------------------- Inspection-VPC addressing
variable "inspection_data_subnet_cidr" {
  description = "Inspection-VPC firewall data subnet (video: 10.100.1.0/24). Hosts the NVA data NICs and the Cloud Router redundant interfaces."
  type        = string
  default     = "10.100.1.0/24"
}

variable "inspection_mgmt_subnet_cidr" {
  description = "Inspection-VPC management subnet (video: 10.100.2.0/24)."
  type        = string
  default     = "10.100.2.0/24"
}

variable "inspection_sync_subnet_cidr" {
  description = "Inspection-VPC HA session sync subnet (video: 10.100.3.0/24)."
  type        = string
  default     = "10.100.3.0/24"
}

variable "nva1_data_ip" {
  description = "NVA-1 data NIC (video: 10.100.1.11)."
  type        = string
  default     = "10.100.1.11"
}

variable "nva2_data_ip" {
  description = "NVA-2 data NIC (video: 10.100.1.12)."
  type        = string
  default     = "10.100.1.12"
}

variable "nva1_mgmt_ip" {
  description = "NVA-1 management NIC (video: 10.100.2.11)."
  type        = string
  default     = "10.100.2.11"
}

variable "nva2_mgmt_ip" {
  description = "NVA-2 management NIC (video: 10.100.2.12)."
  type        = string
  default     = "10.100.2.12"
}

variable "nva1_sync_ip" {
  description = "NVA-1 HA sync NIC (video: 10.100.3.11)."
  type        = string
  default     = "10.100.3.11"
}

variable "nva2_sync_ip" {
  description = "NVA-2 HA sync NIC (video: 10.100.3.12)."
  type        = string
  default     = "10.100.3.12"
}

variable "separate_nic_vpcs" {
  description = <<-EOT
    Compute Engine requires every NIC of a VM to be in a different VPC network, so the
    management (10.100.2.0/24) and HA sync (10.100.3.0/24) NICs shown in the video cannot
    live in Inspection-VPC together with the data NIC (10.100.1.0/24).
      true  (default) : create Inspection-Mgmt-VPC and Inspection-Sync-VPC holding those /24s,
                        and attach nic1 (mgmt) and nic2 (sync) of each NVA to them.
      false           : single-NIC NVAs on the data subnet only; the mgmt and sync /24s are
                        still created as subnets of Inspection-VPC, as drawn in the video.
  EOT
  type        = bool
  default     = true
}

variable "cr_if0_ip" {
  description = "Regional Cloud Router redundant BGP interface cr-if0 (lab value, not shown in the video)."
  type        = string
  default     = "10.100.1.2"
}

variable "cr_if1_ip" {
  description = "Regional Cloud Router redundant BGP interface cr-if1 (lab value, not shown in the video)."
  type        = string
  default     = "10.100.1.3"
}

# ---------------------------------------------------------------- BGP
variable "cloud_router_asn" {
  description = "ASN of the regional Cloud Router in Inspection-VPC (lab value; the video does not show ASNs)."
  type        = number
  default     = 64512
}

variable "nva1_asn" {
  description = "ASN of NVA-1 (lab value; the video does not show ASNs)."
  type        = number
  default     = 65001
}

variable "nva2_asn" {
  description = "ASN of NVA-2 (lab value; the video does not show ASNs)."
  type        = number
  default     = 65002
}

variable "ha_mode" {
  description = <<-EOT
    HA pattern for the single-region NVA pair:
      active_standby_med : Pattern 1 (default) - NVA-1 advertises MED active_med (100),
                           NVA-2 advertises MED standby_med (200). Deterministic symmetry, no session sync.
      active_active_ecmp : Pattern 2 - both NVAs advertise MED active_med (100); Cloud Router
                           installs both as ECMP next hops. conntrackd replicates conntrack state
                           over the HA sync NIC (10.100.3.0/24) when separate_nic_vpcs = true.
  EOT
  type        = string
  default     = "active_standby_med"

  validation {
    condition     = contains(["active_standby_med", "active_active_ecmp"], var.ha_mode)
    error_message = "ha_mode must be active_standby_med or active_active_ecmp."
  }
}

variable "active_med" {
  description = "MED of NVA-1 (and of NVA-2 in active_active_ecmp mode). Video: 100."
  type        = number
  default     = 100
}

variable "standby_med" {
  description = "MED of NVA-2 in active_standby_med mode. Video: 200."
  type        = number
  default     = 200
}

variable "enable_bfd" {
  description = "Enable BFD on the Router Appliance BGP sessions so failover takes seconds instead of the 60 s BGP hold timer."
  type        = bool
  default     = true
}

variable "enable_cloud_nat" {
  description = "Cloud NAT for outbound package installs (FRR, tcpdump) on VMs without external IPs. Not on the inspection path; the NVAs never SNAT inspected traffic."
  type        = bool
  default     = true
}

variable "stateful_inspection" {
  description = "Make the NVAs behave like stateful firewalls: drop forwarded packets that belong to no known connection (INVALID)."
  type        = bool
  default     = true
}

variable "nva_machine_type" {
  description = "NVA machine type. Multi-NIC VMs need at least one vCPU per NIC."
  type        = string
  default     = "e2-standard-4"
}

variable "workload_machine_type" {
  type    = string
  default = "e2-small"
}

variable "vm_image" {
  type    = string
  default = "debian-cloud/debian-12"
}
