locals {
  vsys_location = {
    vsys = {
      name        = "vsys1"
      ngfw_device = "localhost.localdomain"
    }
  }
}

# --- Brownfield Address Objects (pre-existing on fw-edge-01) ---
resource "panos_address" "legacy_dmz_web_01" {
  location    = local.vsys_location
  name        = "legacy-dmz-web-01"
  ip_netmask  = "198.51.100.20/32"
  description = "Brownfield DMZ web server"
}

resource "panos_address" "legacy_corp_desktop_01" {
  location    = local.vsys_location
  name        = "legacy-corp-desktop-01"
  ip_netmask  = "192.0.2.140/32"
  description = "Brownfield internal corp desktop"
}

resource "panos_address" "legacy_ext_client_01" {
  location    = local.vsys_location
  name        = "legacy-ext-client-01"
  ip_netmask  = "203.0.113.10/32"
  description = "Brownfield external test client"
}

resource "panos_address" "legacy_dns_resolver" {
  location    = local.vsys_location
  name        = "legacy-dns-resolver"
  ip_netmask  = "203.0.113.53/32"
  description = "Brownfield external lab DNS resolver"
}

# --- Brownfield Address Group ---
resource "panos_address_group" "grp_dmz_web_servers" {
  location    = local.vsys_location
  name        = "grp-dmz-web-servers"
  static      = [panos_address.legacy_dmz_web_01.name]
  description = "Brownfield DMZ web server tier"
}

# --- Brownfield Services & Service Group ---
resource "panos_service" "svc_tcp_80" {
  location    = local.vsys_location
  name        = "svc-tcp-80"
  description = "Brownfield HTTP service TCP/80"
  protocol    = { tcp = { destination_port = "80" } }
}

resource "panos_service" "svc_tcp_443" {
  location    = local.vsys_location
  name        = "svc-tcp-443"
  description = "Brownfield HTTPS service TCP/443"
  protocol    = { tcp = { destination_port = "443" } }
}

resource "panos_service_group" "grp_web_ports" {
  location = local.vsys_location
  name     = "grp-web-ports"
  members  = [panos_service.svc_tcp_80.name, panos_service.svc_tcp_443.name]
}
