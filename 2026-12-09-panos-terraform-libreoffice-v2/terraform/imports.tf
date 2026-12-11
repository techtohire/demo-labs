# Declarative Terraform import blocks for all 9 existing brownfield PAN-OS resources.
# PaloAltoNetworks/panos v2 uses Base64-encoded JSON import IDs.

import {
  to = panos_address.legacy_dmz_web_01
  id = base64encode(jsonencode({ location = local.vsys_location, name = "legacy-dmz-web-01" }))
}

import {
  to = panos_address.legacy_corp_desktop_01
  id = base64encode(jsonencode({ location = local.vsys_location, name = "legacy-corp-desktop-01" }))
}

import {
  to = panos_address.legacy_ext_client_01
  id = base64encode(jsonencode({ location = local.vsys_location, name = "legacy-ext-client-01" }))
}

import {
  to = panos_address.legacy_dns_resolver
  id = base64encode(jsonencode({ location = local.vsys_location, name = "legacy-dns-resolver" }))
}

import {
  to = panos_address_group.grp_dmz_web_servers
  id = base64encode(jsonencode({ location = local.vsys_location, name = "grp-dmz-web-servers" }))
}

import {
  to = panos_service.svc_tcp_80
  id = base64encode(jsonencode({ location = local.vsys_location, name = "svc-tcp-80" }))
}

import {
  to = panos_service.svc_tcp_443
  id = base64encode(jsonencode({ location = local.vsys_location, name = "svc-tcp-443" }))
}

import {
  to = panos_service_group.grp_web_ports
  id = base64encode(jsonencode({ location = local.vsys_location, name = "grp-web-ports" }))
}

import {
  to = panos_security_policy.edge_rules
  id = base64encode(jsonencode({ location = local.vsys_location, names = ["legacy-allow-icmp-diag"] }))
}
