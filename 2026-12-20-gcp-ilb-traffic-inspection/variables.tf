variable "project_id" {
  description = "Google Cloud project that hosts the hub (Trust + Untrust VPCs, NVAs, ILBs) and both spoke VPCs."
  type        = string
}

variable "name_prefix" {
  description = "Prefix for load balancer, health check and route names."
  type        = string
  default     = "ilb-inspect"
}

# ---------------------------------------------------------------- regions / zones
variable "region" {
  description = "Region of the hub, both ILBs and (by default) both spokes."
  type        = string
  default     = "us-central1"
}

variable "region_spoke_a" {
  description = "Region of Spoke A. Empty = var.region. A different region needs global access on the ILB (enabled by default)."
  type        = string
  default     = ""
}

variable "region_spoke_b" {
  description = "Region of Spoke B. Empty = var.region. A different region needs global access on the ILB (enabled by default)."
  type        = string
  default     = ""
}

variable "zone_nva1" {
  description = "Zone of NVA-1 (lab choice: us-central1-a)."
  type        = string
  default     = "us-central1-a"
}

variable "zone_nva2" {
  description = "Zone of NVA-2 (lab choice: us-central1-b, a second zone for resilience)."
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

# ---------------------------------------------------------------- spoke addressing (video values)
variable "spoke_a_cidr" {
  description = "Spoke A VPC CIDR (video: 10.10.0.0/16)."
  type        = string
  default     = "10.10.0.0/16"
}

variable "spoke_a_subnet_cidr" {
  description = "Spoke A subnet (video: 10.10.1.0/24)."
  type        = string
  default     = "10.10.1.0/24"
}

variable "vm_a_ip" {
  description = "Workload VM-A internal IP (video: 10.10.1.10)."
  type        = string
  default     = "10.10.1.10"
}

variable "spoke_b_cidr" {
  description = "Spoke B VPC CIDR (video: 10.20.0.0/16)."
  type        = string
  default     = "10.20.0.0/16"
}

variable "spoke_b_subnet_cidr" {
  description = "Spoke B subnet (video: 10.20.1.0/24)."
  type        = string
  default     = "10.20.1.0/24"
}

variable "vm_b_ip" {
  description = "Server VM-B internal IP (video: 10.20.1.20)."
  type        = string
  default     = "10.20.1.20"
}

# ---------------------------------------------------------------- hub addressing (video values)
variable "trust_subnet_cidr" {
  description = "Hub Trust VPC subnet (video: 10.0.1.0/24). Holds NVA nic0 and the Forward ILB."
  type        = string
  default     = "10.0.1.0/24"
}

variable "untrust_subnet_cidr" {
  description = "Hub Untrust VPC subnet (video: 10.0.2.0/24). Holds NVA nic1 and the Return ILB."
  type        = string
  default     = "10.0.2.0/24"
}

variable "forward_ilb_ip" {
  description = "Forward ILB VIP on the Trust side (video: 10.0.1.50)."
  type        = string
  default     = "10.0.1.50"
}

variable "return_ilb_ip" {
  description = "Return ILB VIP on the Untrust side (video: 10.0.2.50)."
  type        = string
  default     = "10.0.2.50"
}

variable "nva1_trust_ip" {
  description = "NVA-1 nic0 in the Trust VPC (video: 10.0.1.11)."
  type        = string
  default     = "10.0.1.11"
}

variable "nva1_untrust_ip" {
  description = "NVA-1 nic1 in the Untrust VPC (video: 10.0.2.11)."
  type        = string
  default     = "10.0.2.11"
}

variable "nva2_trust_ip" {
  description = "NVA-2 nic0 in the Trust VPC (video: 10.0.1.12)."
  type        = string
  default     = "10.0.1.12"
}

variable "nva2_untrust_ip" {
  description = "NVA-2 nic1 in the Untrust VPC (video: 10.0.2.12)."
  type        = string
  default     = "10.0.2.12"
}

# ---------------------------------------------------------------- ILB settings
variable "allow_global_access" {
  description = "Enable --allow-global-access on both ILB forwarding rules (video: required when spokes live in other regions)."
  type        = bool
  default     = true
}

variable "nva_ha_mode" {
  description = <<-EOT
    How the two NVAs share traffic on both ILBs.
    "active_standby" (default, stateful-safe, no SNAT): NVA-1 is the primary backend and
    NVA-2 the failover backend of BOTH the Forward and the Return ILB, so every forward
    and return packet is inspected by NVA-1 until it fails health checks.
    "active_active": both NVAs are active backends. NOT stateful-safe on its own: GCP's
    directional 5-tuple hash sends about half of the return packets to the NVA without
    the session state. Only use it together with SNAT on the NVAs or stateful session
    sync between NVA-1 and NVA-2 (conntrackd / FGSP / HA3).
  EOT
  type        = string
  default     = "active_standby"

  validation {
    condition     = contains(["active_standby", "active_active"], var.nva_ha_mode)
    error_message = "nva_ha_mode must be active_standby (default, stateful-safe) or active_active."
  }
}

variable "session_affinity" {
  description = <<-EOT
    Session affinity of both ILB backend services. Only matters in Active/Active mode
    (nva_ha_mode = "active_active"), where NONE = 5-tuple hash (video: "Maglev hashes the
    5-tuple"). Note that this hash is directional, so it does not keep return traffic on
    the same NVA (see README). In Active/Standby mode the active NVA is chosen by the
    failover policy, not by hashing.
  EOT
  type        = string
  default     = "NONE"

  validation {
    condition     = contains(["NONE", "CLIENT_IP", "CLIENT_IP_PROTO", "CLIENT_IP_PORT_PROTO"], var.session_affinity)
    error_message = "session_affinity must be NONE, CLIENT_IP, CLIENT_IP_PROTO or CLIENT_IP_PORT_PROTO."
  }
}

variable "health_check_port" {
  description = "TCP port the NVAs answer ILB health checks on (lab choice: a small HTTP-less TCP listener started by the NVA startup script)."
  type        = number
  default     = 80
}

variable "route_priority" {
  description = "Priority of the custom static routes that point to the ILBs (lower number wins between equal prefixes)."
  type        = number
  default     = 100
}

# ---------------------------------------------------------------- NVA behavior
variable "stateful_inspection" {
  description = "Make the NVAs behave like stateful firewalls: drop forwarded packets that belong to no known connection (INVALID), e.g. a reply that lands on the wrong NVA."
  type        = bool
  default     = true
}

variable "denied_tcp_ports" {
  description = "TCP destination ports the NVA policy denies (video: explicit deny for TCP 3389)."
  type        = list(number)
  default     = [3389]
}

variable "enable_cloud_nat" {
  description = "Cloud NAT for outbound package installs (tcpdump, conntrack tools) on VMs without external IPs. Not on the inspection path; the NVAs never SNAT inspected traffic."
  type        = bool
  default     = true
}

variable "nva_machine_type" {
  description = "NVA machine type. Multi-NIC VMs need at least one vCPU per NIC."
  type        = string
  default     = "e2-standard-2"
}

variable "workload_machine_type" {
  type    = string
  default = "e2-small"
}

variable "vm_image" {
  type    = string
  default = "debian-cloud/debian-12"
}
