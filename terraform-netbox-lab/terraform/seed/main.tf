locals {
  primary_ip_keys = [
    for k, v in var.ip_addresses : k if try(v.is_primary, false)
  ]
  primary_ip_key = local.primary_ip_keys[0]
}

resource "netbox_site" "branch" {
  name        = var.site.name
  slug        = var.site.slug
  status      = var.site.status
  description = var.site.description
}

resource "netbox_vlan" "branch" {
  for_each = var.vlans

  vid         = each.value.vid
  name        = each.value.name
  status      = each.value.status
  description = each.value.description
  site_id     = netbox_site.branch.id
}

resource "netbox_prefix" "branch" {
  for_each = var.prefixes

  prefix      = each.value.prefix
  status      = each.value.status
  description = each.value.description
  site_id     = netbox_site.branch.id
  vlan_id     = netbox_vlan.branch[each.value.vlan_key].id
}

resource "netbox_manufacturer" "labnet" {
  name = var.router.manufacturer_name
}

resource "netbox_device_type" "router" {
  manufacturer_id = netbox_manufacturer.labnet.id
  model           = var.router.device_type_model
  slug            = var.router.device_type_slug
}

resource "netbox_device_role" "branch_router" {
  name      = var.router.role_name
  color_hex = var.router.role_color_hex
}

resource "netbox_device" "router" {
  name           = var.router.device_name
  device_type_id = netbox_device_type.router.id
  role_id        = netbox_device_role.branch_router.id
  site_id        = netbox_site.branch.id
  status         = var.router.status
}

resource "netbox_device_interface" "router" {
  for_each = var.router.interfaces

  device_id   = netbox_device.router.id
  name        = each.value.name
  type        = each.value.type
  description = each.value.description
}

resource "netbox_ip_address" "branch" {
  for_each = var.ip_addresses

  ip_address  = each.value.ip_address
  status      = each.value.status
  dns_name    = each.value.dns_name
  description = each.value.description

  device_interface_id = each.value.interface_key != null ? netbox_device_interface.router[each.value.interface_key].id : null
}

resource "netbox_device_primary_ip" "router" {
  device_id          = netbox_device.router.id
  ip_address_id      = netbox_ip_address.branch[local.primary_ip_key].id
  ip_address_version = 4
}
