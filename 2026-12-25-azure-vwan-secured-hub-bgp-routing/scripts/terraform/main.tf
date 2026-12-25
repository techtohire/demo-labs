resource "azurerm_resource_group" "net" {
  name     = var.resource_group_name
  location = var.location
}

resource "azurerm_virtual_wan" "prod" {
  name                = "vwan-prod-global"
  resource_group_name = azurerm_resource_group.net.name
  location            = azurerm_resource_group.net.location
  type                = "Standard"
}

resource "azurerm_virtual_hub" "eastus" {
  name                   = "vhub-eastus-sec"
  resource_group_name    = azurerm_resource_group.net.name
  location               = azurerm_resource_group.net.location
  virtual_wan_id         = azurerm_virtual_wan.prod.id
  address_prefix         = var.hub_address_prefix
  hub_routing_preference = var.hub_routing_preference
}

resource "azurerm_firewall_policy" "hub" {
  name                = "afwp-eastus-hub"
  resource_group_name = azurerm_resource_group.net.name
  location            = azurerm_resource_group.net.location
  sku                 = "Premium"
  private_ip_ranges   = ["10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10"]

  intrusion_detection {
    mode = "Alert"
  }
}

resource "azurerm_firewall_policy_rule_collection_group" "east_west" {
  name               = "rcg-east-west-and-egress"
  firewall_policy_id = azurerm_firewall_policy.hub.id
  priority           = 200

  network_rule_collection {
    name     = "nrc-app-to-db"
    priority = 210
    action   = "Allow"

    rule {
      name                  = "allow-spoke-a-to-spoke-b-postgres"
      protocols             = ["TCP"]
      source_addresses      = ["10.10.1.0/24"]
      destination_addresses = ["10.20.2.0/24"]
      destination_ports     = ["5432"]
    }

    rule {
      name                  = "allow-onprem-to-spoke-a-https"
      protocols             = ["TCP"]
      source_addresses      = ["172.16.0.0/16"]
      destination_addresses = ["10.10.1.0/24"]
      destination_ports     = ["443"]
    }
  }

  application_rule_collection {
    name     = "arc-internet-egress"
    priority = 310
    action   = "Allow"

    rule {
      name             = "allow-package-mirrors-https"
      source_addresses = ["10.10.1.0/24"]
      destination_fqdns = [
        "archive.ubuntu.com",
        "security.ubuntu.com",
        "api.github.com"
      ]
      protocols {
        type = "Https"
        port = 443
      }
    }
  }
}

resource "azurerm_firewall" "hub_fw" {
  name                = "afw-eastus-hub"
  location            = azurerm_resource_group.net.location
  resource_group_name = azurerm_resource_group.net.name
  sku_name            = "AZFW_Hub"
  sku_tier            = "Premium"
  firewall_policy_id  = azurerm_firewall_policy.hub.id

  virtual_hub {
    virtual_hub_id  = azurerm_virtual_hub.eastus.id
    public_ip_count = 1
  }
}

resource "azurerm_virtual_hub_routing_intent" "eastus" {
  name           = "ri-eastus-all-traffic"
  virtual_hub_id = azurerm_virtual_hub.eastus.id

  routing_policy {
    name         = "PrivateTrafficPolicy"
    destinations = ["PrivateTraffic"]
    next_hop     = azurerm_firewall.hub_fw.id
  }

  routing_policy {
    name         = "InternetTrafficPolicy"
    destinations = ["Internet"]
    next_hop     = azurerm_firewall.hub_fw.id
  }
}

resource "azurerm_virtual_network" "spoke_a" {
  name                = "vnet-spoke-a-app"
  location            = azurerm_resource_group.net.location
  resource_group_name = azurerm_resource_group.net.name
  address_space       = [var.spoke_a_cidr]
}

resource "azurerm_subnet" "spoke_a_app" {
  name                 = "snet-app-tier"
  resource_group_name  = azurerm_resource_group.net.name
  virtual_network_name = azurerm_virtual_network.spoke_a.name
  address_prefixes     = ["10.10.1.0/24"]
}

resource "azurerm_virtual_network" "spoke_b" {
  name                = "vnet-spoke-b-data"
  location            = azurerm_resource_group.net.location
  resource_group_name = azurerm_resource_group.net.name
  address_space       = [var.spoke_b_cidr]
}

resource "azurerm_subnet" "spoke_b_data" {
  name                 = "snet-data-tier"
  resource_group_name  = azurerm_resource_group.net.name
  virtual_network_name = azurerm_virtual_network.spoke_b.name
  address_prefixes     = ["10.20.2.0/24"]
}

resource "azurerm_virtual_hub_connection" "spoke_a" {
  name                      = "conn-spoke-a-app"
  virtual_hub_id            = azurerm_virtual_hub.eastus.id
  remote_virtual_network_id = azurerm_virtual_network.spoke_a.id
  internet_security_enabled = true

  depends_on = [azurerm_virtual_hub_routing_intent.eastus]
}

resource "azurerm_virtual_hub_connection" "spoke_b" {
  name                      = "conn-spoke-b-data"
  virtual_hub_id            = azurerm_virtual_hub.eastus.id
  remote_virtual_network_id = azurerm_virtual_network.spoke_b.id
  internet_security_enabled = true

  depends_on = [azurerm_virtual_hub_routing_intent.eastus]
}

output "virtual_hub_id" {
  value = azurerm_virtual_hub.eastus.id
}

output "firewall_private_ip" {
  value = azurerm_firewall.hub_fw.virtual_hub[0].private_ip_address
}

output "firewall_public_ips" {
  value = azurerm_firewall.hub_fw.virtual_hub[0].public_ip_addresses
}
