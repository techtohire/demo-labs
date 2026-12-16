package main

import rego.v1

# Reusable compliant fixtures

default_compliant_edge := {
	"device": "vyos-r1",
	"management_ip": "10.20.0.1",
	"wan_interface": "eth1",
	"ssh": {
		"enabled": true,
		"port": 22,
		"listen_addresses": ["10.20.0.1"],
		"disable_password_auth": true,
	},
	"insecure_services": {
		"telnet_enabled": false,
		"http_api_enabled": false,
		"http_mgmt_enabled": false,
	},
	"logging": {
		"remote_syslog_hosts": ["10.0.0.100"],
	},
	"ntp": {
		"servers": ["10.0.0.50"],
	},
	"bgp": {
		"enabled": false,
		"local_as": null,
		"neighbors": [],
	},
	"firewall": {
		"wan_input_default_action": "drop",
		"wan_input_rules": [
			{"id": 10, "action": "accept", "state": ["established", "related"], "protocol": null, "description": "Allow established and related flows"},
		],
	},
}

default_compliant_core := {
	"device": "frr-core",
	"management_ip": "10.12.0.2",
	"wan_interface": null,
	"ssh": {
		"enabled": true,
		"port": 22,
		"listen_addresses": ["10.12.0.2"],
		"disable_password_auth": true,
	},
	"insecure_services": {
		"telnet_enabled": false,
		"http_api_enabled": false,
		"http_mgmt_enabled": false,
	},
	"logging": {
		"remote_syslog_hosts": ["10.0.0.100"],
	},
	"ntp": {
		"servers": ["10.0.0.50"],
	},
	"bgp": {
		"enabled": true,
		"local_as": 65001,
		"neighbors": [
			{"ip": "10.23.0.2", "remote_as": 65002, "description": "peer to vyos-r2", "has_password": true, "maximum_prefix": 100},
		],
	},
	"firewall": {
		"wan_input_default_action": null,
		"wan_input_rules": [],
	},
}

# Baseline compliance

test_compliant_edge_no_denies if {
	msgs := deny with input as default_compliant_edge
	count(msgs) == 0
}

test_compliant_core_no_denies if {
	msgs := deny with input as default_compliant_core
	count(msgs) == 0
}

# Rule 1: SSH

test_ssh_disabled if {
	msgs := deny with input as object.union(default_compliant_edge, {"ssh": {"enabled": false}})
	count(msgs) > 0
}

test_ssh_empty_listen_addresses if {
	msgs := deny with input as object.union(default_compliant_edge, {"ssh": {"enabled": true, "listen_addresses": []}})
	count(msgs) > 0
}

test_ssh_missing_management_ip if {
	msgs := deny with input as object.union(default_compliant_edge, {"ssh": {"enabled": true, "listen_addresses": ["192.168.1.1"]}})
	count(msgs) > 0
}

test_ssh_wildcard_0000 if {
	msgs := deny with input as object.union(default_compliant_edge, {"ssh": {"enabled": true, "listen_addresses": ["0.0.0.0"]}})
	count(msgs) > 0
}

test_ssh_wildcard_ipv6 if {
	msgs := deny with input as object.union(default_compliant_edge, {"ssh": {"enabled": true, "listen_addresses": ["::"]}})
	count(msgs) > 0
}

test_ssh_extra_address if {
	msgs := deny with input as object.union(default_compliant_edge, {"ssh": {"enabled": true, "listen_addresses": ["10.20.0.1", "192.168.1.1"]}})
	count(msgs) > 0
}

# Rule 2: Insecure services

test_telnet_enabled if {
	msgs := deny with input as object.union(default_compliant_edge, {"insecure_services": {"telnet_enabled": true, "http_api_enabled": false, "http_mgmt_enabled": false}})
	count(msgs) > 0
}

test_http_api_enabled if {
	msgs := deny with input as object.union(default_compliant_edge, {"insecure_services": {"telnet_enabled": false, "http_api_enabled": true, "http_mgmt_enabled": false}})
	count(msgs) > 0
}

test_http_mgmt_enabled if {
	msgs := deny with input as object.union(default_compliant_edge, {"insecure_services": {"telnet_enabled": false, "http_api_enabled": false, "http_mgmt_enabled": true}})
	count(msgs) > 0
}

# Rule 3: Remote syslog

test_no_syslog_hosts if {
	msgs := deny with input as object.union(default_compliant_edge, {"logging": {"remote_syslog_hosts": []}})
	count(msgs) > 0
}

# Rule 4: NTP

test_no_ntp_servers if {
	msgs := deny with input as object.union(default_compliant_edge, {"ntp": {"servers": []}})
	count(msgs) > 0
}

# Rule 5: BGP neighbor hardening

test_bgp_neighbor_no_password if {
	msgs := deny with input as object.union(default_compliant_core, {"bgp": {"enabled": true, "local_as": 65001, "neighbors": [{"ip": "10.23.0.2", "remote_as": 65002, "description": "peer", "has_password": false, "maximum_prefix": 100}]}})
	count(msgs) > 0
}

test_bgp_neighbor_max_prefix_null if {
	msgs := deny with input as object.union(default_compliant_core, {"bgp": {"enabled": true, "local_as": 65001, "neighbors": [{"ip": "10.23.0.2", "remote_as": 65002, "description": "peer", "has_password": true, "maximum_prefix": null}]}})
	count(msgs) > 0
}

test_bgp_neighbor_max_prefix_zero if {
	msgs := deny with input as object.union(default_compliant_core, {"bgp": {"enabled": true, "local_as": 65001, "neighbors": [{"ip": "10.23.0.2", "remote_as": 65002, "description": "peer", "has_password": true, "maximum_prefix": 0}]}})
	count(msgs) > 0
}

test_bgp_neighbor_max_prefix_negative if {
	msgs := deny with input as object.union(default_compliant_core, {"bgp": {"enabled": true, "local_as": 65001, "neighbors": [{"ip": "10.23.0.2", "remote_as": 65002, "description": "peer", "has_password": true, "maximum_prefix": -1}]}})
	count(msgs) > 0
}

test_bgp_neighbor_max_prefix_too_high if {
	msgs := deny with input as object.union(default_compliant_core, {"bgp": {"enabled": true, "local_as": 65001, "neighbors": [{"ip": "10.23.0.2", "remote_as": 65002, "description": "peer", "has_password": true, "maximum_prefix": 10001}]}})
	count(msgs) > 0
}

test_bgp_neighbor_empty_description if {
	msgs := deny with input as object.union(default_compliant_core, {"bgp": {"enabled": true, "local_as": 65001, "neighbors": [{"ip": "10.23.0.2", "remote_as": 65002, "description": "", "has_password": true, "maximum_prefix": 100}]}})
	count(msgs) > 0
}

test_bgp_neighbor_whitespace_description if {
	msgs := deny with input as object.union(default_compliant_core, {"bgp": {"enabled": true, "local_as": 65001, "neighbors": [{"ip": "10.23.0.2", "remote_as": 65002, "description": "   ", "has_password": true, "maximum_prefix": 100}]}})
	count(msgs) > 0
}

test_bgp_disabled_no_neighbor_checks if {
	msgs := deny with input as object.union(default_compliant_edge, {"bgp": {"enabled": false, "local_as": null, "neighbors": [{"ip": "10.0.0.1", "remote_as": 65002, "description": "", "has_password": false, "maximum_prefix": null}]}})
	count(msgs) == 0
}

# Rule 6: Edge WAN firewall

test_wan_default_action_not_drop if {
	msgs := deny with input as object.union(default_compliant_edge, {"firewall": {"wan_input_default_action": "accept", "wan_input_rules": [{"id": 10, "action": "accept", "state": ["established", "related"], "protocol": null, "description": "Allow established"}]}})
	count(msgs) > 0
}

test_wan_default_action_null if {
	msgs := deny with input as object.union(default_compliant_edge, {"firewall": {"wan_input_default_action": null, "wan_input_rules": [{"id": 10, "action": "accept", "state": ["established", "related"], "protocol": null, "description": "Allow established"}]}})
	count(msgs) > 0
}

test_wan_no_accept_rules if {
	msgs := deny with input as object.union(default_compliant_edge, {"firewall": {"wan_input_default_action": "drop", "wan_input_rules": [{"id": 10, "action": "deny", "state": [], "protocol": null, "description": "Block all"}]}})
	count(msgs) > 0
}

test_wan_empty_rules if {
	msgs := deny with input as object.union(default_compliant_edge, {"firewall": {"wan_input_default_action": "drop", "wan_input_rules": []}})
	count(msgs) > 0
}

test_core_exempt_from_wan_rules if {
	msgs := deny with input as default_compliant_core
	count(msgs) == 0
}
