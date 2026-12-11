output "imported_brownfield_objects" {
  value = {
    addresses      = [panos_address.legacy_dmz_web_01.name, panos_address.legacy_corp_desktop_01.name, panos_address.legacy_ext_client_01.name, panos_address.legacy_dns_resolver.name]
    address_groups = [panos_address_group.grp_dmz_web_servers.name]
    services       = [panos_service.svc_tcp_80.name, panos_service.svc_tcp_443.name]
    service_groups = [panos_service_group.grp_web_ports.name]
  }
}

output "new_spreadsheet_objects" {
  value = {
    addresses      = keys(panos_address.spreadsheet)
    address_groups = keys(panos_address_group.spreadsheet)
    services       = keys(panos_service.spreadsheet)
    service_groups = keys(panos_service_group.spreadsheet)
  }
}

output "managed_rule_names" {
  value = [for r in panos_security_policy.edge_rules.rules : r.name]
}
