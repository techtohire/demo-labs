variable "location" {
  description = "Azure region for the Secured Virtual Hub and spoke VNets."
  type        = string
  default     = "eastus"
}

variable "resource_group_name" {
  description = "Resource group name for the Azure Virtual WAN lab."
  type        = string
  default     = "rg-prod-vwan-eastus"
}

variable "hub_address_prefix" {
  description = "Address prefix for the Secured Virtual Hub (minimum /23 recommended)."
  type        = string
  default     = "10.100.0.0/23"
}

variable "hub_routing_preference" {
  description = "Hub routing preference for hybrid BGP tie-breaking (ExpressRoute, VpnGateway, or ASPath)."
  type        = string
  default     = "ExpressRoute"
}

variable "spoke_a_cidr" {
  description = "Address space for Spoke A (App tier)."
  type        = string
  default     = "10.10.0.0/16"
}

variable "spoke_b_cidr" {
  description = "Address space for Spoke B (Data tier)."
  type        = string
  default     = "10.20.0.0/16"
}
