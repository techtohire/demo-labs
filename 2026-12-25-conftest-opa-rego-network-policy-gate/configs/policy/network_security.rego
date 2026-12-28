package main

import rego.v1

deny contains msg if {
    input.services.telnet == true
    msg := "CRITICAL: Legacy cleartext Telnet daemon must be disabled on core routers"
}

deny contains msg if {
    input.ssh.password_auth == true
    msg := "HIGH: SSH PasswordAuthentication must be disabled (require Ed25519 pubkey only)"
}

deny contains msg if {
    some cidr in input.ssh.allowed_cidrs
    cidr == "0.0.0.0/0"
    msg := "CRITICAL: Unrestricted 0.0.0.0/0 SSH management exposure is prohibited"
}

deny contains msg if {
    input.bgp.ttl_security == false
    msg := "HIGH: eBGP GTSM TTL-Security (RFC 5082) must be enabled on all edge peers"
}
