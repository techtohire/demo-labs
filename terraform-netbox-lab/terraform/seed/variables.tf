variable "netbox_server_url" {
  description = "Optional NetBox server URL override (defaults to NETBOX_SERVER_URL env var)."
  type        = string
  default     = null
}

variable "netbox_api_token" {
  description = "Optional NetBox API token override (defaults to NETBOX_API_TOKEN env var)."
  type        = string
  default     = null
  sensitive   = true
}

variable "site" {
  description = "Simulated branch site definition."
  type = object({
    name        = string
    slug        = string
    status      = string
    description = string
  })
}

variable "vlans" {
  description = "Map of branch VLANs to create in NetBox."
  type = map(object({
    vid         = number
    name        = string
    status      = string
    description = string
  }))
}

variable "prefixes" {
  description = "Map of RFC 5737 IPv4 prefixes to create in NetBox."
  type = map(object({
    prefix      = string
    status      = string
    vlan_key    = string
    description = string
  }))
}

variable "router" {
  description = "Simulated branch router hardware, role, device, and interfaces."
  type = object({
    manufacturer_name = string
    device_type_model = string
    device_type_slug  = string
    role_name         = string
    role_color_hex    = string
    device_name       = string
    status            = string
    interfaces = map(object({
      name        = string
      type        = string
      description = string
    }))
  })
}

variable "ip_addresses" {
  description = "Map of RFC 5737 IPv4 addresses to seed into NetBox."
  type = map(object({
    ip_address    = string
    status        = string
    dns_name      = string
    description   = string
    interface_key = optional(string)
    is_primary    = optional(bool, false)
  }))
}
