# 1) New Address Objects compiled from LibreOffice Calc 'Addresses' tab
resource "panos_address" "spreadsheet" {
  for_each    = var.spreadsheet_addresses
  location    = local.vsys_location
  name        = each.key
  ip_netmask  = each.value.ip_netmask
  description = each.value.description
}

# 2) New Static Address Groups compiled from 'Address_Groups' tab
resource "panos_address_group" "spreadsheet" {
  for_each    = var.spreadsheet_address_groups
  location    = local.vsys_location
  name        = each.key
  static      = each.value.static
  description = each.value.description

  depends_on = [
    panos_address.legacy_dmz_web_01,
    panos_address.legacy_corp_desktop_01,
    panos_address.legacy_ext_client_01,
    panos_address.legacy_dns_resolver,
    panos_address.spreadsheet,
  ]
}

# 3) New TCP/UDP Services compiled from 'Services' tab
resource "panos_service" "spreadsheet" {
  for_each    = var.spreadsheet_services
  location    = local.vsys_location
  name        = each.key
  description = each.value.description

  protocol = each.value.protocol == "tcp" ? {
    tcp = { destination_port = each.value.port }
  } : {
    udp = { destination_port = each.value.port }
  }
}

# 4) New Service Groups compiled from 'Service_Groups' tab
resource "panos_service_group" "spreadsheet" {
  for_each = var.spreadsheet_service_groups
  location = local.vsys_location
  name     = each.key
  members  = each.value.members

  depends_on = [
    panos_service.svc_tcp_80,
    panos_service.svc_tcp_443,
    panos_service.spreadsheet,
  ]
}

# 5) Unified Ordered Security Policy (Imported Brownfield Rule + Spreadsheet Rules)
locals {
  legacy_rules = [
    {
      name                  = "legacy-allow-icmp-diag"
      rule_type             = "universal"
      source_zones          = ["trust"]
      destination_zones     = ["dmz"]
      source_addresses      = [panos_address.legacy_corp_desktop_01.name]
      destination_addresses = [panos_address_group.grp_dmz_web_servers.name]
      applications          = ["ping"]
      services              = ["application-default"]
      action                = "allow"
      description           = "Brownfield pre-Terraform ICMP diagnostic rule"
    }
  ]

  compiled_rules = [
    for r in var.spreadsheet_rules : {
      name                  = r.name
      rule_type             = "universal"
      source_zones          = r.source_zones
      destination_zones     = r.destination_zones
      source_addresses      = r.source_addresses
      destination_addresses = r.destination_addresses
      applications          = r.applications
      services              = r.services
      action                = r.action
      description           = r.description
    }
  ]
}

resource "panos_security_policy" "edge_rules" {
  location = local.vsys_location
  rules    = concat(local.legacy_rules, local.compiled_rules)

  depends_on = [
    panos_address.spreadsheet,
    panos_address_group.grp_dmz_web_servers,
    panos_address_group.spreadsheet,
    panos_service.spreadsheet,
    panos_service_group.grp_web_ports,
    panos_service_group.spreadsheet,
  ]
}
