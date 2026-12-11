output "network_name" {
  description = "Name of the isolated internal Docker bridge network."
  value       = docker_network.lab.name
}

output "network_subnet" {
  description = "CIDR subnet configured on the lab Docker bridge network."
  value       = var.network_subnet
}

output "volume_name" {
  description = "Name of the named Docker volume backing Redis persistence."
  value       = docker_volume.data.name
}

output "web_container_name" {
  description = "Name of the Nginx web-tier container."
  value       = docker_container.web.name
}

output "web_ip" {
  description = "Static IPv4 address of the Nginx web-tier container on the lab network."
  value       = var.web_ip
}

output "data_container_name" {
  description = "Name of the Redis data-tier container."
  value       = docker_container.data.name
}

output "data_ip" {
  description = "Static IPv4 address of the Redis data-tier container on the lab network."
  value       = var.data_ip
}
