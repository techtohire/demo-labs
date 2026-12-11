variable "netbox_url" {
  description = "Base URL of your local NetBox lab instance."
  type        = string
  default     = "http://127.0.0.1:8085"
}

variable "netbox_api_token" {
  description = "Dummy lab API token configured in docker-compose.yml (replace in real environments)."
  type        = string
  sensitive   = true
}

variable "webhook_receiver_url" {
  description = "Internal Docker URL of the local webhook receiver."
  type        = string
  default     = "http://nb-events-receiver:8086/webhook"
}

variable "webhook_signing_secret" {
  description = "Dummy HMAC-SHA512 signing secret shared between NetBox and the lab receiver."
  type        = string
  sensitive   = true
}

variable "lab_site_name" {
  description = "Name of the lab site used in NetBox."
  type        = string
  default     = "Lab-DC1"
}
