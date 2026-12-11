# Stage 2: Read network truth directly back from NetBox via data sources ONLY.
# Zero state sharing with terraform/seed — NetBox is the sole source of truth.

data "netbox_site" "branch" {
  slug = var.site_slug
}

data "netbox_vlans" "branch" {
  filter {
    name  = "site_id"
    value = tostring(data.netbox_site.branch.id)
  }
}

data "netbox_prefixes" "branch" {
  filter {
    name  = "site_id"
    value = tostring(data.netbox_site.branch.id)
  }
}

data "netbox_ip_addresses" "all" {}

data "netbox_devices" "router" {
  filter {
    name  = "name"
    value = var.device_name
  }
  filter {
    name  = "site_id"
    value = tostring(data.netbox_site.branch.id)
  }
}

data "netbox_device_interfaces" "router" {
  filter {
    name  = "device_id"
    value = tostring(local.router_device.device_id)
  }
}

data "netbox_ip_addresses" "router_interface_ips" {
  for_each = {
    for iface in data.netbox_device_interfaces.router.interfaces :
    iface.name => iface.id
  }

  filter {
    name  = "interface_id"
    value = tostring(each.value)
  }
}

locals {
  router_device = data.netbox_devices.router.devices[0]

  # Sort VLANs deterministically by zero-padded VID
  vlans_by_sort_key = {
    for v in data.netbox_vlans.branch.vlans :
    format("%04d-%s", v.vid, v.name) => {
      vid         = v.vid
      name        = v.name
      description = try(v.description, "")
    }
  }
  sorted_vlans = [
    for k in sort(keys(local.vlans_by_sort_key)) : local.vlans_by_sort_key[k]
  ]

  # Sort Prefixes deterministically by CIDR string
  prefixes_by_cidr = {
    for p in data.netbox_prefixes.branch.prefixes :
    p.prefix => {
      prefix      = p.prefix
      description = try(p.description, "")
    }
  }
  sorted_prefixes = [
    for k in sort(keys(local.prefixes_by_cidr)) : local.prefixes_by_cidr[k]
  ]

  # Normalize and sort all IP addresses deterministically by address string
  ip_entries_by_addr = {
    for ip in data.netbox_ip_addresses.all.ip_addresses :
    ip.ip_address => {
      id          = ip.id
      address     = ip.ip_address
      dns_name    = try(ip.dns_name, "")
      description = try(ip.description, "")
    }
  }
  sorted_ips = [
    for k in sort(keys(local.ip_entries_by_addr)) : local.ip_entries_by_addr[k]
  ]

  # Sort router interfaces deterministically by name, attaching IPs queried per interface
  interfaces_by_name = {
    for iface in data.netbox_device_interfaces.router.interfaces :
    iface.name => {
      id          = iface.id
      name        = iface.name
      description = try(iface.description, "")
      ip_addresses = sort([
        for ip in data.netbox_ip_addresses.router_interface_ips[iface.name].ip_addresses :
        ip.ip_address
      ])
    }
  }
  sorted_interfaces = [
    for k in sort(keys(local.interfaces_by_name)) : local.interfaces_by_name[k]
  ]

  # Primary IPv4 string read directly from NetBox device record
  primary_ipv4 = coalesce(
    try(local.router_device.primary_ipv4 != "" ? local.router_device.primary_ipv4 : null, null),
    try(local.sorted_interfaces[0].ip_addresses[0], "unassigned")
  )
}

resource "local_file" "router_config" {
  filename = "${path.module}/${var.output_path}"
  content = templatefile("${path.module}/templates/router.cfg.tmpl", {
    site_name        = data.netbox_site.branch.name
    site_slug        = data.netbox_site.branch.slug
    site_description = try(data.netbox_site.branch.description, "")
    hostname         = local.router_device.name
    primary_ipv4     = local.primary_ipv4
    vlans            = local.sorted_vlans
    prefixes         = local.sorted_prefixes
    interfaces       = local.sorted_interfaces
    ip_addresses     = local.sorted_ips
  })
  file_permission = "0644"
}
