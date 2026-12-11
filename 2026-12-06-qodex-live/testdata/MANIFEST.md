# Testdata Manifest: Synthetic Cisco IOS Fixtures

All fixtures in `testdata/` are 100% synthetic Cisco IOS configuration files built strictly with RFC 5737 documentation IP ranges (`192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`) and fictional hostnames. No real credentials, secrets, or production data exist in these files.

## Audit Rules Reference

| Rule ID | Severity | Pass Condition | Fail Condition |
| --- | --- | --- | --- |
| `password-encryption` | medium | `service password-encryption` present | Missing `service password-encryption` (or `no service password-encryption`) |
| `http-server-disabled` | high | `no ip http server` present and `ip http server` absent | `ip http server` enabled (or `no ip http server` missing) |
| `ssh-v2` | high | `ip ssh version 2` present | Missing `ip ssh version 2` |
| `vty-ssh-only` | high | Every `line vty` block has `transport input ssh` (no `telnet`) | Any `line vty` block allows `telnet` (e.g., `transport input telnet` or `transport input telnet ssh`) |
| `ntp-configured` | medium | At least one `ntp server <ip>` configured | Missing `ntp server` |
| `logging-configured` | medium | At least one `logging host <ip>` configured | Missing `logging host` |
| `no-snmpv2c-community` | high | No `snmp-server community` line present | Any `snmp-server community ...` line present (SNMPv2c) |

---

## Fixture Summary & Expected Findings

### 1. `testdata/core-sw-01.cfg`
- **Role:** Hardened / compliant baseline core switch
- **Hostname:** `core-sw-01`
- **IPs Used (RFC 5737):** `192.0.2.129/32`, `192.0.2.2/25`, `192.0.2.1` (gateway), `192.0.2.10` (NTP), `192.0.2.20` (syslog)
- **Expected Finding Count:** `0`
- **Expected Findings:** None (compliant on all 7 rules; uses SNMPv3 group `NETOPS-RO v3 priv`, SSH v2, `transport input ssh` on both `vty 0 4` and `vty 5 15`, `no ip http server`, `service password-encryption`, NTP, and syslog).

### 2. `testdata/edge-rtr-01.cfg`
- **Role:** Non-compliant edge router with multiple security findings
- **Hostname:** `edge-rtr-01`
- **IPs Used (RFC 5737):** `192.0.2.130/32`, `198.51.100.2/30`, `198.51.100.1` (next-hop), `192.0.2.1/25`, `192.0.2.10` (NTP), `192.0.2.20` (syslog)
- **Expected Finding Count:** `5`
- **Expected Findings:**
  1. `password-encryption` — missing `service password-encryption`
  2. `http-server-disabled` — `ip http server` is enabled
  3. `ssh-v2` — missing `ip ssh version 2`
  4. `vty-ssh-only` — `line vty 0 4` uses `transport input telnet`
  5. `no-snmpv2c-community` — `snmp-server community LAB-RO-DEMO RO` configured
- **Compliant Rules:** `ntp-configured` (`192.0.2.10`), `logging-configured` (`192.0.2.20`)

### 3. `testdata/branch-rtr-02.cfg`
- **Role:** Partially compliant branch router with mixed findings
- **Hostname:** `branch-rtr-02`
- **IPs Used (RFC 5737):** `192.0.2.131/32`, `203.0.113.2/30`, `203.0.113.1` (next-hop), `203.0.113.129/25`
- **Expected Finding Count:** `4`
- **Expected Findings:**
  1. `vty-ssh-only` — `line vty 0 4` allows Telnet alongside SSH (`transport input telnet ssh`)
  2. `ntp-configured` — missing `ntp server`
  3. `logging-configured` — missing `logging host`
  4. `no-snmpv2c-community` — `snmp-server community LAB-RW-DEMO RW` configured
- **Compliant Rules:** `password-encryption`, `http-server-disabled`, `ssh-v2`

---

## Aggregate Totals
- **Total Devices:** `3`
- **Compliant Devices:** `1` (`core-sw-01`)
- **Non-Compliant Devices:** `2` (`edge-rtr-01`, `branch-rtr-02`)
- **Total Expected Findings:** `9` (`0 + 5 + 4`)
