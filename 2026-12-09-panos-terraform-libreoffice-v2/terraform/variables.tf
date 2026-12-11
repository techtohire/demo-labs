variable "panos_hostname" {
  type        = string
  description = "PAN-OS management IP (RFC 5737 lab only)"
  default     = "192.0.2.50"
}

variable "panos_api_key" {
  type        = string
  description = "PAN-OS XML API key (passed via TF_VAR_panos_api_key)"
  sensitive   = true
}

variable "spreadsheet_addresses" {
  type = map(object({
    ip_netmask  = string
    description = string
  }))
  default = {}
}

variable "spreadsheet_address_groups" {
  type = map(object({
    static      = list(string)
    description = string
  }))
  default = {}
}

variable "spreadsheet_services" {
  type = map(object({
    protocol    = string
    port        = string
    description = string
  }))
  default = {}
}

variable "spreadsheet_service_groups" {
  type = map(object({
    members = list(string)
  }))
  default = {}
}

variable "spreadsheet_rules" {
  type = list(object({
    name                  = string
    source_zones          = list(string)
    destination_zones     = list(string)
    source_addresses      = list(string)
    destination_addresses = list(string)
    applications          = list(string)
    services              = list(string)
    action                = string
    description           = string
  }))
  default = []
}
