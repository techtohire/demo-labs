output "site" {
  description = "Seeded branch site details."
  value = {
    id          = netbox_site.branch.id
    name        = netbox_site.branch.name
    slug        = netbox_site.branch.slug
    status      = netbox_site.branch.status
    description = netbox_site.branch.description
  }
}

output "vlans" {
  description = "Seeded branch VLANs."
  value = {
    for k, v in netbox_vlan.branch : k => {
      id          = v.id
      vid         = v.vid
      name        = v.name
      description = v.description
    }
  }
}

output "prefixes" {
  description = "Seeded RFC 5737 prefixes."
  value = {
    for k, p in netbox_prefix.branch : k => {
      id          = p.id
      prefix      = p.prefix
      vlan_id     = p.vlan_id
      description = p.description
    }
  }
}

output "router" {
  description = "Seeded branch router and its interfaces."
  value = {
    id           = netbox_device.router.id
    name         = netbox_device.router.name
    site_id      = netbox_device.router.site_id
    primary_ipv4 = netbox_ip_address.branch[local.primary_ip_key].ip_address
    interfaces = {
      for k, iface in netbox_device_interface.router : k => {
        id          = iface.id
        name        = iface.name
        type        = iface.type
        description = iface.description
      }
    }
  }
}

output "ip_addresses" {
  description = "Seeded RFC 5737 IP addresses."
  value = {
    for k, ip in netbox_ip_address.branch : k => {
      id                  = ip.id
      ip_address          = ip.ip_address
      dns_name            = ip.dns_name
      description         = ip.description
      device_interface_id = ip.device_interface_id
    }
  }
}
