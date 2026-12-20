variable "project_id" {
  description = "Google Cloud project that hosts the hub (Trust + Untrust VPCs, optional Sync VPC, NVAs, LBs) and both private spoke VPCs."
  type        = string
}

variable "name_prefix" {
  description = "Prefix for load balancer, health check, and route names."
  type        = string
  default     = "ilb-inspect"
}

# ---------------------------------------------------------------- regions / zones
variable "region" {
  description = "Region of the hub, Trust ILB, Untrust External NLB, and (by default) both spokes."
  type        = string
  default     = "us-central1"
}

variable "region_spoke_a" {
  description = "Region of Spoke A. Empty = var.region. A different region uses global access on the Trust ILB (enabled by default)."
  type        = string
  default     = ""
}

variable "region_spoke_b" {
  description = "Region of Spoke B. Empty = var.region. A different region uses global access on the Trust ILB (enabled by default)."
  type        = string
  default     = ""
}

variable "zone_nva1" {
  description = "Zone of NVA-1 (lab default: us-central1-a)."
  type        = string
  default     = "us-central1-a"
}

variable "zone_nva2" {
  description = "Zone of NVA-2 (lab default: us-central1-b, second zone for resilience)."
  type        = string
  default     = "us-central1-b"
}

variable "zone_vm_a" {
  description = "Zone of Workload VM-A. Empty = first zone of the Spoke A region."
  type        = string
  default     = ""
}

variable "zone_vm_b" {
  description = "Zone of Server VM-B. Empty = first zone of the Spoke B region."
  type        = string
  default     = ""
}

# ---------------------------------------------------------------- private spoke addressing
variable "spoke_a_cidr" {
  description = "Spoke A VPC CIDR (10.10.0.0/16). Peered to Hub Trust VPC."
  type        = string
  default     = "10.10.0.0/16"
}

variable "spoke_a_subnet_cidr" {
  description = "Spoke A subnet (10.10.1.0/24)."
  type        = string
  default     = "10.10.1.0/24"
}

variable "vm_a_ip" {
  description = "Workload VM-A internal IP (10.10.1.10)."
  type        = string
  default     = "10.10.1.10"
}

variable "spoke_b_cidr" {
  description = "Spoke B VPC CIDR (10.20.0.0/16). Also peered to Hub Trust VPC."
  type        = string
  default     = "10.20.0.0/16"
}

variable "spoke_b_subnet_cidr" {
  description = "Spoke B subnet (10.20.1.0/24)."
  type        = string
  default     = "10.20.1.0/24"
}

variable "vm_b_ip" {
  description = "Server VM-B internal IP (10.20.1.20)."
  type        = string
  default     = "10.20.1.20"
}

# ---------------------------------------------------------------- hub addressing
variable "trust_subnet_cidr" {
  description = "Hub Trust VPC subnet (10.0.1.0/24). Private inside zone: holds NVA nic1 and the Trust Internal Passthrough NLB."
  type        = string
  default     = "10.0.1.0/24"
}

variable "untrust_subnet_cidr" {
  description = "Hub Untrust VPC subnet (10.0.2.0/24). Internet-facing outside zone: holds NVA nic0, External Passthrough NLB, and Cloud NAT."
  type        = string
  default     = "10.0.2.0/24"
}

variable "sync_subnet_cidr" {
  description = "Optional Hub Sync VPC subnet (10.0.3.0/24) for NVA nic2 stateful session sync (conntrackd / vendor HA)."
  type        = string
  default     = "10.0.3.0/24"
}

variable "trust_ilb_ip" {
  description = "Trust Internal Passthrough NLB VIP (10.0.1.50). Next hop for all private VPC-to-VPC traffic and default egress/return."
  type        = string
  default     = "10.0.1.50"
}

variable "nva1_trust_ip" {
  description = "NVA-1 nic1 in the Trust VPC (10.0.1.11)."
  type        = string
  default     = "10.0.1.11"
}

variable "nva1_untrust_ip" {
  description = "NVA-1 nic0 in the Untrust VPC (10.0.2.11)."
  type        = string
  default     = "10.0.2.11"
}

variable "nva1_sync_ip" {
  description = "NVA-1 nic2 in the optional Sync VPC (10.0.3.11)."
  type        = string
  default     = "10.0.3.11"
}

variable "nva2_trust_ip" {
  description = "NVA-2 nic1 in the Trust VPC (10.0.1.12)."
  type        = string
  default     = "10.0.1.12"
}

variable "nva2_untrust_ip" {
  description = "NVA-2 nic0 in the Untrust VPC (10.0.2.12)."
  type        = string
  default     = "10.0.2.12"
}

variable "nva2_sync_ip" {
  description = "NVA-2 nic2 in the optional Sync VPC (10.0.3.12)."
  type        = string
  default     = "10.0.3.12"
}

# ---------------------------------------------------------------- HA, symmetry & inspection options
variable "nva_ha_mode" {
  description = "NVA HA mode on both the Trust ILB and Untrust External NLB: 'active_standby' (default: NVA-1 primary, NVA-2 failover, stateful-safe without Trust SNAT) or 'active_active' (both active; pair with enable_trust_snat=true or enable_sync_vpc=true for Internet ingress symmetry)."
  type        = string
  default     = "active_standby"

  validation {
    condition     = contains(["active_standby", "active_active"], var.nva_ha_mode)
    error_message = "nva_ha_mode must be 'active_standby' or 'active_active'."
  }
}

variable "enable_trust_snat" {
  description = "Fix 2: enable SNAT (MASQUERADE) on the NVA Trust NIC (nic1) for Internet ingress (Untrust -> Trust) so spoke replies return directly to the originating NVA instead of hashing across the Trust ILB. Not needed in active_standby."
  type        = bool
  default     = false
}

variable "enable_sync_vpc" {
  description = "Fix 3: provision a dedicated Hub Sync VPC (10.0.3.0/24) and attach nic2 to both NVAs for Active/Active stateful session sync (conntrackd / FortiGate FGSP / Palo Alto HA3)."
  type        = bool
  default     = false
}

variable "stateful_inspection" {
  description = "Drop packets matching conntrack state INVALID on the NVAs (simulates a real stateful firewall that rejects asymmetric return packets with no session)."
  type        = bool
  default     = true
}

variable "denied_tcp_ports" {
  description = "TCP destination ports explicitly dropped and logged by the NVA firewall policy (default: 3389 RDP)."
  type        = list(number)
  default     = [3389]
}

variable "ingress_allowed_cidrs" {
  description = "Source CIDRs permitted to reach the External Passthrough NLB on Untrust (HTTP 80 / HTTPS 443). Restrict to your test IP in production."
  type        = list(string)
  default     = ["0.0.0.0/0"]
}

# ---------------------------------------------------------------- routing / LB / compute options
variable "route_priority" {
  description = "Priority for custom static next-hop-ilb routes in Hub Trust VPC (must be lower than 1000 so 0.0.0.0/0 beats the default Internet gateway route)."
  type        = number
  default     = 100
}

variable "allow_global_access" {
  description = "Enable global access on the Trust Internal Passthrough NLB so spokes in other regions can use it as a next hop."
  type        = bool
  default     = true
}

variable "health_check_port" {
  description = "TCP port probed by both the Trust ILB and Untrust External NLB health checks."
  type        = number
  default     = 8080
}

variable "enable_untrust_cloud_nat" {
  description = "Deploy Cloud NAT in the Hub Untrust VPC so NVAs can reach the Internet for spoke egress and package installs without public IPs on nic0."
  type        = bool
  default     = true
}

variable "nva_machine_type" {
  description = "Machine type for NVA-1 and NVA-2 (minimum 2 vCPUs for 2 NICs, or 3+ vCPUs / e2-standard-4 when enable_sync_vpc=true attaches 3 NICs)."
  type        = string
  default     = "e2-standard-4"
}

variable "workload_machine_type" {
  description = "Machine type for Workload VM-A and Server VM-B."
  type        = string
  default     = "e2-micro"
}

variable "vm_image" {
  description = "Boot disk image family for NVAs and test workloads."
  type        = string
  default     = "debian-cloud/debian-12"
}
