# Multi-Cloud Firewall-as-Code: Translates ONE shared YAML intent catalog
# into BOTH GCP Compute Network Firewall Policy Rules AND Azure Firewall Policy Rule Collections.
locals {
  intent = yamldecode(file("${path.module}/${var.intent_file}"))
  rules  = { for r in local.intent.rules : r.name => r }
}

# --- GCP Firewall Policy generated dynamically from shared YAML ---
resource "google_compute_network_firewall_policy" "prod_policy" {
  name        = "fw-policy-prod-global"
  description = "Multi-cloud Firewall-as-Code managed via GitOps"
}

resource "google_compute_network_firewall_policy_rule" "rules" {
  for_each = local.rules

  firewall_policy = google_compute_network_firewall_policy.prod_policy.name
  priority        = each.value.priority
  direction       = upper(each.value.direction)
  action          = lower(each.value.action)
  enable_logging  = each.value.logging
  description     = each.value.description

  match {
    src_ip_ranges  = each.value.source_cidrs
    dest_ip_ranges = each.value.destination_cidrs

    layer4_configs {
      ip_protocol = lower(each.value.protocol)
      ports       = each.value.ports
    }
  }
}

# --- Azure Firewall Policy generated dynamically from the SAME shared YAML ---
resource "azurerm_resource_group" "netsec" {
  name     = "rg-netsec-fw-as-code"
  location = var.azure_location
}

resource "azurerm_firewall_policy" "prod_azfw" {
  name                = "afwp-prod-gitops"
  resource_group_name = azurerm_resource_group.netsec.name
  location            = azurerm_resource_group.netsec.location
  sku                 = "Standard"
}

resource "azurerm_firewall_policy_rule_collection_group" "gitops_rcg" {
  name               = "rcg-gitops-shared-intent"
  firewall_policy_id = azurerm_firewall_policy.prod_azfw.id
  priority           = 200

  network_rule_collection {
    name     = "nrc-allow-rules"
    priority = 210
    action   = "Allow"

    dynamic "rule" {
      for_each = { for k, v in local.rules : k => v if lower(v.action) == "allow" }
      content {
        name                  = rule.value.name
        protocols             = [title(lower(rule.value.protocol))]
        source_addresses      = rule.value.source_cidrs
        destination_addresses = rule.value.destination_cidrs
        destination_ports     = rule.value.ports
      }
    }
  }

  network_rule_collection {
    name     = "nrc-deny-rules"
    priority = 205
    action   = "Deny"

    dynamic "rule" {
      for_each = { for k, v in local.rules : k => v if lower(v.action) == "deny" }
      content {
        name                  = rule.value.name
        protocols             = [title(lower(rule.value.protocol))]
        source_addresses      = rule.value.source_cidrs
        destination_addresses = rule.value.destination_cidrs
        destination_ports     = rule.value.ports
      }
    }
  }
}
