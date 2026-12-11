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

variable "site_slug" {
  description = "NetBox site slug to query for branch network truth."
  type        = string
  default     = "branch-lab-01"
}

variable "device_name" {
  description = "NetBox router device name to render configuration for."
  type        = string
  default     = "br01-rtr-01"
}

variable "output_path" {
  description = "Output path relative to terraform/render/ for the rendered router config."
  type        = string
  default     = "../../rendered/br01-rtr-01.cfg"
}
