variable "project_prefix" {
  description = "Prefix applied to all Docker resources managed by this Terraform lab."
  type        = string
  default     = "tfdocker-lab"
}

variable "network_subnet" {
  description = "CIDR subnet for the isolated internal Docker bridge network."
  type        = string
  default     = "172.29.42.0/24"
}

variable "network_gateway" {
  description = "Gateway IPv4 address for the isolated internal Docker bridge network."
  type        = string
  default     = "172.29.42.1"
}

variable "web_ip" {
  description = "Static IPv4 address assigned to the Nginx web-tier container on the lab network."
  type        = string
  default     = "172.29.42.10"
}

variable "data_ip" {
  description = "Static IPv4 address assigned to the Redis data-tier container on the lab network."
  type        = string
  default     = "172.29.42.20"
}

variable "web_image" {
  description = "Container image reference for the web tier."
  type        = string
  default     = "nginx:1.27-alpine"
}

variable "data_image" {
  description = "Container image reference for the data tier."
  type        = string
  default     = "redis:7-alpine"
}

variable "app_env" {
  description = "Logical environment name passed to containers via environment variables."
  type        = string
  default     = "lab"
}
