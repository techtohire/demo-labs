# Modern SNMPv3, Prometheus `snmp_exporter`, Blackbox & Alertmanager Practice Lab

Runnable configuration templates and offline security/schema validator from the **Network Technician** deep dive on **Modern SNMPv3, Prometheus `snmp_exporter`, Blackbox Synthetic Probing & Alertmanager**.

## Contents
- `router/snmpv3-iosxe.cfg` — Hardened Cisco IOS XE SNMPv3 `authPriv` (SHA-256 + AES-128) config with `ACL-SNMP-POLLERS`, `snmp-server ifindex persist`, and explicit removal of v1/v2c communities.
- `prometheus/generator.yml` — `snmp_exporter` MIB generator using 64-bit `ifXTable` counters (preventing 32-bit wrap on 10G/100G links) and `bgp4_mib`.
- `prometheus/prometheus.yml` — Multi-target scrape config with `__param_target` relabeling for `snmp_exporter:9116` and `blackbox_exporter:9115`.
- `prometheus/blackbox.yml` — Synthetic probes for ICMPv4, TCP BGP/179, strict HTTPS TLS expiry, and DNS.
- `prometheus/network-alerts.yml` — Flap-damped PromQL alert rules (`NodeDown`, `InterfaceOperDown`, `InterfaceHighErrorRate`, `BgpPeerNotEstablished`, `TlsCertificateExpiringSoon`).
- `prometheus/alertmanager.yml` — Alert routing and `inhibit_rules` preventing 500-alert storms when a core router goes down.
- `validate_monitoring_stack.py` — Automated offline validator checking all 6 config files.

## Quick Local Validation
```bash
python3 validate_monitoring_stack.py
```
