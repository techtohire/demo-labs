variable "vyos_endpoint" {
  type        = string
  default     = "https://192.168.122.101"
  description = "VyOS HTTPS REST API endpoint URL"
}

variable "vyos_api_key" {
  type        = string
  sensitive   = true
  description = "VyOS HTTPS REST API key"
}

variable "vyos_cert_file" {
  type        = string
  default     = "vyos-edge.pem"
  description = "Path to VyOS router TLS certificate PEM"
}
