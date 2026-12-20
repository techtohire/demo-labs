# ---------------------------------------------------------------------------
# Google API reachability in Pattern 2 (no_snat_default_route)
#
# Once the spoke system default route is removed and 0.0.0.0/0 is learned from
# NCC, everything that used to leave through the internet gateway - including
# traffic to Google APIs (*.googleapis.com) - is sent to the NVA pair. The NVAs
# would then have to reach Google APIs on behalf of the spokes.
#
# Fix 1 (recommended): Private Service Connect for Google APIs.
#   A PSC endpoint is a global internal IP inside the spoke VPC. A Cloud DNS
#   private zone makes *.googleapis.com resolve to that IP, so Google API calls
#   go to the PSC endpoint over a VPC-internal route and never depend on the
#   default route. Works for VMs without external IPs.
#
# Fix 2 (simpler alternative / complement): static bypass routes.
#   More-specific routes for 199.36.153.8/30 (private.googleapis.com) and
#   199.36.153.4/30 (restricted.googleapis.com) to the default internet
#   gateway win over the NCC 0.0.0.0/0 by longest-prefix match. Requires the
#   VMs (or their DNS) to use the private/restricted Google APIs domains.
#   Optionally also 35.191.0.0/16 and 130.211.0.0/22 so spoke VMs behind a
#   Google Cloud load balancer still answer health-check probes.
# ---------------------------------------------------------------------------
locals {
  psc_enabled = local.no_snat && var.enable_psc_google_apis
  dns_enabled = local.psc_enabled && var.enable_psc_private_dns

  google_api_bypass_ranges = {
    private-googleapis    = "199.36.153.8/30"
    restricted-googleapis = "199.36.153.4/30"
  }
  health_check_bypass_ranges = {
    hc-35-191  = "35.191.0.0/16"
    hc-130-211 = "130.211.0.0/22"
  }
  bypass_ranges_a = merge(
    local.no_snat && var.enable_google_api_bypass_routes ? local.google_api_bypass_ranges : {},
    local.no_snat && var.enable_health_check_bypass_routes ? local.health_check_bypass_ranges : {},
  )
}

# ---------------------------------------------------------------- VPC-A (Project A)
resource "google_compute_global_address" "psc_a" {
  provider     = google.project_a
  count        = local.psc_enabled ? 1 : 0
  name         = "vpc-a-psc-google-apis"
  address_type = "INTERNAL"
  purpose      = "PRIVATE_SERVICE_CONNECT"
  network      = google_compute_network.spoke_a.id
  address      = var.psc_endpoint_ip_a
}

resource "google_compute_global_forwarding_rule" "psc_a" {
  provider              = google.project_a
  count                 = local.psc_enabled ? 1 : 0
  name                  = "vpc-a-psc-google-apis"
  target                = var.psc_google_apis_target
  network               = google_compute_network.spoke_a.id
  ip_address            = google_compute_global_address.psc_a[0].id
  load_balancing_scheme = ""
}

resource "google_dns_managed_zone" "psc_a" {
  provider   = google.project_a
  count      = local.dns_enabled ? 1 : 0
  name       = "vpc-a-googleapis"
  dns_name   = "googleapis.com."
  visibility = "private"

  private_visibility_config {
    networks {
      network_url = google_compute_network.spoke_a.id
    }
  }

  depends_on = [google_project_service.project_a]
}

resource "google_dns_record_set" "psc_a_apex" {
  provider     = google.project_a
  count        = local.dns_enabled ? 1 : 0
  managed_zone = google_dns_managed_zone.psc_a[0].name
  name         = "googleapis.com."
  type         = "A"
  ttl          = 300
  rrdatas      = [google_compute_global_address.psc_a[0].address]
}

resource "google_dns_record_set" "psc_a_wildcard" {
  provider     = google.project_a
  count        = local.dns_enabled ? 1 : 0
  managed_zone = google_dns_managed_zone.psc_a[0].name
  name         = "*.googleapis.com."
  type         = "CNAME"
  ttl          = 300
  rrdatas      = ["googleapis.com."]
}

resource "google_compute_route" "bypass_a" {
  provider         = google.project_a
  for_each         = local.bypass_ranges_a
  name             = "vpc-a-bypass-${each.key}"
  network          = google_compute_network.spoke_a.id
  dest_range       = each.value
  priority         = 900
  next_hop_gateway = "default-internet-gateway"
  description      = "Pattern 2 bypass: keep ${each.value} on the internet gateway instead of the NCC default route"
}

# ---------------------------------------------------------------- VPC-B (Project B)
resource "google_compute_global_address" "psc_b" {
  provider     = google.project_b
  count        = local.psc_enabled ? 1 : 0
  name         = "vpc-b-psc-google-apis"
  address_type = "INTERNAL"
  purpose      = "PRIVATE_SERVICE_CONNECT"
  network      = google_compute_network.spoke_b.id
  address      = var.psc_endpoint_ip_b
}

resource "google_compute_global_forwarding_rule" "psc_b" {
  provider              = google.project_b
  count                 = local.psc_enabled ? 1 : 0
  name                  = "vpc-b-psc-google-apis"
  target                = var.psc_google_apis_target
  network               = google_compute_network.spoke_b.id
  ip_address            = google_compute_global_address.psc_b[0].id
  load_balancing_scheme = ""
}

resource "google_dns_managed_zone" "psc_b" {
  provider   = google.project_b
  count      = local.dns_enabled ? 1 : 0
  name       = "vpc-b-googleapis"
  dns_name   = "googleapis.com."
  visibility = "private"

  private_visibility_config {
    networks {
      network_url = google_compute_network.spoke_b.id
    }
  }

  depends_on = [google_project_service.project_b]
}

resource "google_dns_record_set" "psc_b_apex" {
  provider     = google.project_b
  count        = local.dns_enabled ? 1 : 0
  managed_zone = google_dns_managed_zone.psc_b[0].name
  name         = "googleapis.com."
  type         = "A"
  ttl          = 300
  rrdatas      = [google_compute_global_address.psc_b[0].address]
}

resource "google_dns_record_set" "psc_b_wildcard" {
  provider     = google.project_b
  count        = local.dns_enabled ? 1 : 0
  managed_zone = google_dns_managed_zone.psc_b[0].name
  name         = "*.googleapis.com."
  type         = "CNAME"
  ttl          = 300
  rrdatas      = ["googleapis.com."]
}

resource "google_compute_route" "bypass_b" {
  provider         = google.project_b
  for_each         = local.bypass_ranges_a
  name             = "vpc-b-bypass-${each.key}"
  network          = google_compute_network.spoke_b.id
  dest_range       = each.value
  priority         = 900
  next_hop_gateway = "default-internet-gateway"
  description      = "Pattern 2 bypass: keep ${each.value} on the internet gateway instead of the NCC default route"
}
