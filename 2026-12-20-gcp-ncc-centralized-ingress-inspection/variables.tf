# ---------------------------------------------------------------- projects
variable "hub_project_id" {
  description = "Central inspection project: Untrust VPC, Trust VPC, External Passthrough NLB, Cloud Router, NCC Star hub and both NVAs."
  type        = string
}

variable "project_a_id" {
  description = "Project A: spoke VPC-A (10.10.0.0/16) in us-central1. May be the same project ID as the hub for a single-project lab."
  type        = string
}

variable "project_b_id" {
  description = "Project B: spoke VPC-B (10.20.0.0/16) in europe-west1. May be the same project ID as the hub for a single-project lab."
  type        = string
}

variable "name_prefix" {
  description = "Prefix for resource names."
  type        = string
  default     = "ncc-ingress"
}

# ---------------------------------------------------------------- ingress return-path pattern
variable "ingress_return_mode" {
  description = <<-EOT
    How spoke replies to internet clients are brought back to the firewall that owns the session:
      snat                  : Pattern 1 (default, most common for internet ingress). The NVA applies
                              DNAT (external VIP -> workload) and SNAT to its own Trust NIC IP
                              (10.100.1.10 / 10.100.2.10). Replies go to that Trust IP, which the
                              spokes learn through NCC, so they return to the same NVA. The spoke
                              system default route stays. The workload sees the NVA Trust IP, not
                              the client (preserve the client IP at L7 with X-Forwarded-For / Proxy Protocol).
      no_snat_default_route : Pattern 2 (no SNAT). The NVAs advertise 0.0.0.0/0 into NCC over BGP
                              (NVA-1 MED 100, NVA-2 MED 200, or equal MED for ECMP). The spoke
                              system default route to the internet gateway is removed
                              (delete_default_routes_on_create = true), so replies to internet
                              clients follow the NCC default route back to the NVAs. Workloads see
                              the real client IP. Google API reachability is kept with Private
                              Service Connect for Google APIs (and/or static bypass routes).
  EOT
  type        = string
  default     = "snat"

  validation {
    condition     = contains(["snat", "no_snat_default_route"], var.ingress_return_mode)
    error_message = "ingress_return_mode must be \"snat\" or \"no_snat_default_route\"."
  }
}

variable "ha_mode" {
  description = <<-EOT
    HA pattern of the NVA pair:
      active_standby_med : (default) NVA-1 advertises MED active_med (100), NVA-2 advertises MED
                           standby_med (200). In no_snat_default_route mode the External Passthrough
                           NLB also uses NVA-1 as primary and NVA-2 as failover backend, so inbound
                           connections and spoke replies land on the same NVA.
      active_active_ecmp : both NVAs advertise MED active_med (100) and both are active NLB backends.
                           conntrackd replicates session state over the HA sync VPC so a reply that
                           reaches the other NVA is still matched.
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

# ---------------------------------------------------------------- regions / zones
variable "region_hub" {
  description = "Region of the Untrust VPC, Trust VPC and both NVAs (video: us-central1)."
  type        = string
  default     = "us-central1"
}

variable "region_a" {
  description = "Region of VPC-A and the web VM (video: us-central1)."
  type        = string
  default     = "us-central1"
}

variable "region_b" {
  description = "Region of VPC-B and the web VM (video: europe-west1)."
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
  description = "VPC-A web VM internal IP (video: 10.10.1.10)."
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
  description = "VPC-B web VM internal IP (video: 10.20.1.10)."
  type        = string
  default     = "10.20.1.10"
}

# ---------------------------------------------------------------- Untrust VPC addressing
variable "untrust_cidr" {
  description = "Untrust VPC address space (video: 10.200.0.0/16)."
  type        = string
  default     = "10.200.0.0/16"
}

variable "untrust_subnet_a_cidr" {
  description = "Untrust subnet in us-central1 for NVA-1 nic0 (video: NVA-1 untrust nic0 = 10.200.1.10)."
  type        = string
  default     = "10.200.1.0/24"
}

variable "untrust_subnet_b_cidr" {
  description = "Untrust subnet for NVA-2 nic0 (video: NVA-2 untrust nic0 = 10.200.2.10)."
  type        = string
  default     = "10.200.2.0/24"
}

variable "nva1_untrust_ip" {
  description = "NVA-1 untrust nic0 (video: 10.200.1.10)."
  type        = string
  default     = "10.200.1.10"
}

variable "nva2_untrust_ip" {
  description = "NVA-2 untrust nic0 (video: 10.200.2.10)."
  type        = string
  default     = "10.200.2.10"
}

# ---------------------------------------------------------------- Trust VPC addressing
variable "trust_cidr" {
  description = "Trust VPC address space (video: 10.100.0.0/16)."
  type        = string
  default     = "10.100.0.0/16"
}

variable "trust_subnet_a_cidr" {
  description = "Trust subnet for NVA-1 nic1 and its Cloud Router BGP interfaces (video: NVA-1 trust nic1 = 10.100.1.10)."
  type        = string
  default     = "10.100.1.0/24"
}

variable "trust_subnet_b_cidr" {
  description = "Trust subnet for NVA-2 nic1 and its Cloud Router BGP interfaces (video: NVA-2 trust nic1 = 10.100.2.10)."
  type        = string
  default     = "10.100.2.0/24"
}

variable "nva1_trust_ip" {
  description = "NVA-1 trust nic1 (video: 10.100.1.10). Pattern 1 SNAT address of NVA-1."
  type        = string
  default     = "10.100.1.10"
}

variable "nva2_trust_ip" {
  description = "NVA-2 trust nic1 (video: 10.100.2.10). Pattern 1 SNAT address of NVA-2."
  type        = string
  default     = "10.100.2.10"
}

variable "cr_nva1_if0_ip" {
  description = "Cloud Router BGP interface for NVA-1 (lab value, not shown in the video)."
  type        = string
  default     = "10.100.1.2"
}

variable "cr_nva1_if1_ip" {
  description = "Redundant Cloud Router BGP interface for NVA-1 (lab value)."
  type        = string
  default     = "10.100.1.3"
}

variable "cr_nva2_if0_ip" {
  description = "Cloud Router BGP interface for NVA-2 (lab value, not shown in the video)."
  type        = string
  default     = "10.100.2.2"
}

variable "cr_nva2_if1_ip" {
  description = "Redundant Cloud Router BGP interface for NVA-2 (lab value)."
  type        = string
  default     = "10.100.2.3"
}

# ---------------------------------------------------------------- HA sync VPC (active_active_ecmp)
variable "sync_subnet_cidr" {
  description = "HA session sync subnet in a separate Sync VPC (multi-NIC VMs need one VPC per NIC)."
  type        = string
  default     = "10.100.3.0/24"
}

variable "nva1_sync_ip" {
  description = "NVA-1 HA sync nic2 (used only when ha_mode = active_active_ecmp)."
  type        = string
  default     = "10.100.3.11"
}

variable "nva2_sync_ip" {
  description = "NVA-2 HA sync nic2 (used only when ha_mode = active_active_ecmp)."
  type        = string
  default     = "10.100.3.12"
}

# ---------------------------------------------------------------- BGP
variable "cloud_router_asn" {
  description = "ASN of the Cloud Router in the Trust VPC (lab value; the video does not show ASNs)."
  type        = number
  default     = 64512
}

variable "nva1_asn" {
  description = "ASN of NVA-1 (lab value)."
  type        = number
  default     = 65001
}

variable "nva2_asn" {
  description = "ASN of NVA-2 (lab value)."
  type        = number
  default     = 65002
}

variable "enable_bfd" {
  description = "Enable BFD on the Router Appliance BGP sessions so BGP withdrawal after an NVA failure takes seconds."
  type        = bool
  default     = true
}

# ---------------------------------------------------------------- front door / services
variable "external_vip_address" {
  description = "Optional fixed regional external IP for the External Passthrough NLB front door. null = allocate one automatically. (The video illustrates the VIP as 34.120.50.10.)"
  type        = string
  default     = null
}

variable "service_ports" {
  description = <<-EOT
    Published ingress services: frontend TCP port on the external VIP -> backend workload.
    Default mirrors the video: port 80 is published to the VPC-A web VM 10.10.1.10.
    Port 8080 additionally publishes the VPC-B web VM 10.20.1.10 so both spokes can be tested.
  EOT
  type = map(object({
    backend      = string # "a" = VPC-A web VM, "b" = VPC-B web VM
    backend_port = number
  }))
  default = {
    "80"   = { backend = "a", backend_port = 80 }
    "8080" = { backend = "b", backend_port = 80 }
  }

  validation {
    condition     = alltrue([for k, v in var.service_ports : contains(["a", "b"], v.backend) && can(tonumber(k))])
    error_message = "service_ports keys must be TCP port numbers and backend must be \"a\" or \"b\"."
  }
}

variable "health_check_port" {
  description = "TCP port of the health-check listener started on each NVA for the External Passthrough NLB probes."
  type        = number
  default     = 8081
}

variable "stateful_inspection" {
  description = "Make the NVAs behave like stateful firewalls: drop forwarded packets that belong to no known connection (INVALID)."
  type        = bool
  default     = true
}

# ---------------------------------------------------------------- Google APIs in Pattern 2
variable "enable_psc_google_apis" {
  description = "no_snat_default_route mode: create a Private Service Connect endpoint for Google APIs in each spoke VPC, so Google API traffic uses the PSC internal IP instead of the default route through the NVAs."
  type        = bool
  default     = true
}

variable "psc_google_apis_target" {
  description = "PSC for Google APIs bundle: \"all-apis\" (most Google APIs) or \"vpc-sc\" (VPC Service Controls supported APIs only)."
  type        = string
  default     = "all-apis"

  validation {
    condition     = contains(["all-apis", "vpc-sc"], var.psc_google_apis_target)
    error_message = "psc_google_apis_target must be \"all-apis\" or \"vpc-sc\"."
  }
}

variable "psc_endpoint_ip_a" {
  description = "PSC for Google APIs endpoint IP in VPC-A (must be inside 10.10.0.0/16 and outside its subnets)."
  type        = string
  default     = "10.10.100.100"
}

variable "psc_endpoint_ip_b" {
  description = "PSC for Google APIs endpoint IP in VPC-B (must be inside 10.20.0.0/16 and outside its subnets)."
  type        = string
  default     = "10.20.100.100"
}

variable "enable_psc_private_dns" {
  description = "Create a Cloud DNS private zone for googleapis.com in each spoke that resolves *.googleapis.com to the spoke's PSC endpoint."
  type        = bool
  default     = true
}

variable "enable_google_api_bypass_routes" {
  description = "no_snat_default_route mode: add static routes in the spokes for the Private Google Access ranges (199.36.153.8/30 private.googleapis.com, 199.36.153.4/30 restricted.googleapis.com) to the default internet gateway, as a simpler alternative or complement to PSC."
  type        = bool
  default     = false
}

variable "enable_health_check_bypass_routes" {
  description = "no_snat_default_route mode: add static routes in the spokes for the Google Cloud load balancer health-check ranges (35.191.0.0/16, 130.211.0.0/22) to the default internet gateway, so spoke VMs behind a Google load balancer still answer health checks."
  type        = bool
  default     = false
}

variable "enable_hub_cloud_nat" {
  description = "Cloud NAT on the Untrust VPC so the NVAs (no external IPs) can install packages (FRR, socat, conntrackd). Not on the ingress path."
  type        = bool
  default     = true
}

variable "enable_spoke_cloud_nat" {
  description = "snat mode only: Cloud NAT for the spoke VMs (package installs, no external IPs). Never created in no_snat_default_route mode, where spoke egress follows the NCC default route."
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
