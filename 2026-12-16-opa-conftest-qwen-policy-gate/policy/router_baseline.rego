package main

import rego.v1

# Rule 1: Management-Plane SSH Restriction

deny contains msg if {
	not input.ssh.enabled
	msg := sprintf("%s: SSH must be enabled for administrative access", [input.device])
}

deny contains msg if {
	input.ssh.enabled
	count(input.ssh.listen_addresses) == 0
	msg := sprintf("%s: ssh.listen_addresses must be non-empty and contain the management_ip", [input.device])
}

deny contains msg if {
	input.ssh.enabled
	count(input.ssh.listen_addresses) > 0
	not input.management_ip in input.ssh.listen_addresses
	msg := sprintf("%s: ssh.listen_addresses must contain the management_ip %s", [input.device, input.management_ip])
}

deny contains msg if {
	input.ssh.enabled
	"0.0.0.0" in input.ssh.listen_addresses
	msg := sprintf("%s: ssh.listen_addresses must not contain wildcard address 0.0.0.0", [input.device])
}

deny contains msg if {
	input.ssh.enabled
	"::" in input.ssh.listen_addresses
	msg := sprintf("%s: ssh.listen_addresses must not contain wildcard address ::", [input.device])
}

deny contains msg if {
	input.ssh.enabled
	some addr in input.ssh.listen_addresses
	addr != input.management_ip
	addr != "0.0.0.0"
	addr != "::"
	msg := sprintf("%s: ssh.listen_addresses must not contain address %s other than management_ip %s", [input.device, addr, input.management_ip])
}

# Rule 2: Disable Insecure Legacy Management Services

deny contains msg if {
	input.insecure_services.telnet_enabled
	msg := sprintf("%s: telnet management must be disabled (insecure_services.telnet_enabled must be false)", [input.device])
}

deny contains msg if {
	input.insecure_services.http_api_enabled
	msg := sprintf("%s: unauthenticated HTTP API management must be disabled (insecure_services.http_api_enabled must be false)", [input.device])
}

deny contains msg if {
	input.insecure_services.http_mgmt_enabled
	msg := sprintf("%s: unencrypted HTTP management must be disabled (insecure_services.http_mgmt_enabled must be false)", [input.device])
}

# Rule 3: Remote Syslog Required

deny contains msg if {
	count(input.logging.remote_syslog_hosts) == 0
	msg := sprintf("%s: logging.remote_syslog_hosts must contain at least one remote syslog collector", [input.device])
}

# Rule 4: NTP Time Synchronization Required

deny contains msg if {
	count(input.ntp.servers) == 0
	msg := sprintf("%s: ntp.servers must contain at least one NTP server for time synchronization", [input.device])
}

# Rule 5: BGP Neighbor Hardening

deny contains msg if {
	input.bgp.enabled
	some neighbor in input.bgp.neighbors
	not neighbor.has_password
	msg := sprintf("%s: BGP neighbor %s must have session authentication enabled (has_password must be true)", [input.device, neighbor.ip])
}

deny contains msg if {
	input.bgp.enabled
	some neighbor in input.bgp.neighbors
	not is_number(neighbor.maximum_prefix)
	msg := sprintf("%s: BGP neighbor %s must have maximum_prefix configured as an integer", [input.device, neighbor.ip])
}

deny contains msg if {
	input.bgp.enabled
	some neighbor in input.bgp.neighbors
	is_number(neighbor.maximum_prefix)
	neighbor.maximum_prefix <= 0
	msg := sprintf("%s: BGP neighbor %s maximum_prefix must be greater than 0", [input.device, neighbor.ip])
}

deny contains msg if {
	input.bgp.enabled
	some neighbor in input.bgp.neighbors
	is_number(neighbor.maximum_prefix)
	neighbor.maximum_prefix > 10000
	msg := sprintf("%s: BGP neighbor %s maximum_prefix must be less than or equal to 10000", [input.device, neighbor.ip])
}

deny contains msg if {
	input.bgp.enabled
	some neighbor in input.bgp.neighbors
	not is_string(neighbor.description)
	msg := sprintf("%s: BGP neighbor %s must have a non-empty description", [input.device, neighbor.ip])
}

deny contains msg if {
	input.bgp.enabled
	some neighbor in input.bgp.neighbors
	is_string(neighbor.description)
	trim_space(neighbor.description) == ""
	msg := sprintf("%s: BGP neighbor %s must have a non-empty description", [input.device, neighbor.ip])
}

# Rule 6: Edge Router WAN Input Firewall

deny contains msg if {
	input.wan_interface != null
	input.firewall.wan_input_default_action != "drop"
	msg := sprintf("%s: WAN input firewall default action must be \"drop\" on edge routers", [input.device])
}

has_wan_accept_rule if {
	some rule in input.firewall.wan_input_rules
	rule.action == "accept"
}

deny contains msg if {
	input.wan_interface != null
	not has_wan_accept_rule
	msg := sprintf("%s: WAN input firewall rules must contain at least one explicit \"accept\" rule on edge routers", [input.device])
}
