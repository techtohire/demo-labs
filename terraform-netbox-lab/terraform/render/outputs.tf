output "rendered_config_path" {
  description = "Path to the rendered router configuration file."
  value       = local_file.router_config.filename
}

output "site" {
  description = "Site queried from NetBox."
  value = {
    id          = data.netbox_site.branch.id
    name        = data.netbox_site.branch.name
    slug        = data.netbox_site.branch.slug
    description = try(data.netbox_site.branch.description, "")
  }
}

output "router_hostname" {
  description = "Router hostname read from NetBox."
  value       = local.router_device.name
}

output "router_primary_ipv4" {
  description = "Router primary IPv4 address read from NetBox."
  value       = local.primary_ipv4
}

output "counts" {
  description = "Summary counts of NetBox objects rendered into the router config."
  value = {
    vlans        = length(local.sorted_vlans)
    prefixes     = length(local.sorted_prefixes)
    interfaces   = length(local.sorted_interfaces)
    ip_addresses = length(local.sorted_ips)
  }
}
