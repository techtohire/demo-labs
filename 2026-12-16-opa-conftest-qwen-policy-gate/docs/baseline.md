# Lab Network Security Baseline

This document defines the plain-English security and operational compliance baseline for routed network devices in the `opa-conftest-qwen` lab (VyOS edge routers and the FRR core router). Every router configuration exported to normalized JSON must satisfy all applicable rules below before changes are accepted into the network repository and deployed.

## Scope

- **All devices**: Management-plane SSH, insecure legacy services, remote syslog, NTP, and BGP rules (when BGP is enabled).
- **Edge routers** (`wan_interface` is not `null`, e.g., `vyos-r1`, `vyos-r2`): WAN input firewall rules apply in addition to all-device rules.
- **Core routers** (`wan_interface` is `null`, e.g., `frr-core`): WAN input firewall rules do not apply.

## Compliance Rules

### 1. Management-Plane SSH Restriction
- SSH must be enabled for administrative access (`ssh.enabled` must be `true`).
- SSH must listen **only** on the device's designated `management_ip`.
- `ssh.listen_addresses` must be non-empty, must contain `management_ip`, must not include wildcard addresses (`0.0.0.0` or `::`), and must not include any IP address other than `management_ip`.

### 2. Disable Insecure Legacy Management Services
- Telnet management must be disabled (`insecure_services.telnet_enabled` must be `false`).
- Unauthenticated or exposed HTTP API management must be disabled (`insecure_services.http_api_enabled` must be `false`).
- Unencrypted HTTP management must be disabled (`insecure_services.http_mgmt_enabled` must be `false`).

### 3. Remote Syslog Required
- Every router must forward logs to at least one remote syslog collector.
- `logging.remote_syslog_hosts` must contain at least one non-empty collector host/IP entry.

### 4. NTP Time Synchronization Required
- Every router must synchronize clocks with at least one NTP server so logs, routing events, and security audits have accurate timestamps.
- `ntp.servers` must contain at least one non-empty NTP server entry.

### 5. BGP Neighbor Hardening
- Whenever BGP is enabled on a device (`bgp.enabled` is `true`), **every** configured neighbor in `bgp.neighbors` must enforce all three controls:
  1. **Session Authentication**: `has_password` must be `true` (MD5/TCP authentication configured; never leave BGP peering unauthenticated).
  2. **Prefix Limit**: `maximum_prefix` must be configured as an integer strictly greater than `0` and less than or equal to `10000` (must not be `null`, `0`, negative, or above `10000`).
  3. **Operational Description**: `description` must be a non-empty string identifying the peer or circuit.

### 6. Edge Router WAN Input Firewall
- On edge routers where `wan_interface` is not `null`:
  1. The WAN input firewall default action (`firewall.wan_input_default_action`) must be `"drop"` (never `"accept"` or `null`).
  2. `firewall.wan_input_rules` must contain at least one explicit `"accept"` rule (for example, permitting `established`/`related` sessions and required control-plane traffic) so allowed traffic is explicitly documented rather than permitted by default.
- Core routers (`wan_interface` is `null`) are exempt from this rule.

## Violation Message Expectations

Policy violations should clearly identify the device name (`input.device`) and explain which baseline control failed (including the specific BGP neighbor IP when a BGP neighbor rule fails) so engineers and CI/CD logs can trace and remediate issues quickly.
