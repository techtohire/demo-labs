# 1. Edge Service Loopback (dummy interface dum0)
resource "vyos_config_block_tree" "edge_dummy_dum0" {
  path = "interfaces dummy dum0"
  configs = {
    "address"     = "203.0.113.1/24"
    "description" = "Edge-Service-Loopback-Managed-by-OpenTofu"
  }
}

# 2. Inbound BGP Prefix-List (strictly permits peer prefixes only)
resource "vyos_config_block_tree" "prefix_list_peer_in" {
  path = "policy prefix-list PL-PEER-IN"
  configs = {
    "description"     = "Strict-Inbound-Filter-from-AS65002"
    "rule 10 action"  = "permit"
    "rule 10 prefix"  = "198.51.100.0/24"
    "rule 20 action"  = "permit"
    "rule 20 prefix"  = "10.255.0.2/32"
  }
}

# 3. eBGP Peering with vyos-peer (AS 65002)
resource "vyos_config_block_tree" "bgp_as65001" {
  path = "protocols bgp"
  depends_on = [
    vyos_config_block_tree.edge_dummy_dum0,
    vyos_config_block_tree.prefix_list_peer_in,
  ]
  configs = {
    "system-as"                                                      = "65001"
    "parameters router-id"                                           = "10.255.0.1"
    "neighbor 10.10.12.2 remote-as"                                  = "65002"
    "neighbor 10.10.12.2 description"                                = "eBGP-to-vyos-peer-AS65002"
    "neighbor 10.10.12.2 address-family ipv4-unicast prefix-list import" = "PL-PEER-IN"
    "address-family ipv4-unicast network 203.0.113.0/24"             = ""
    "address-family ipv4-unicast network 10.255.0.1/32"              = ""
  }
}

# 4. Managed Partner Static Route
resource "vyos_config_block_tree" "partner_static_route" {
  path = "protocols static route 192.0.2.0/24"
  configs = {
    "next-hop 10.10.12.2" = ""
    "description"         = "Managed-Partner-Route-via-Peer"
  }
}
