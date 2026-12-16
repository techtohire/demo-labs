# Router Compliance Audit Report

- **Generated (UTC)**: `2026-12-16T10:21:20.912729+00:00`
- **Conftest version**: `Conftest: 0.71.1`
- **Policy directory**: `/home/netops/opa-lab/policy`
- **LLM model**: `qwen4-35b-a3b` (endpoint and API key redacted)
- **Mode**: `AUDIT ONLY — NO CHANGES APPLIED`

## Summary

| Device | Platform | Role | Violations | Status | Command Validation Flags |
|--------|----------|------|------------|--------|--------------------------|
| `frr-core` | `frr` | `core` | 7 | **NON-COMPLIANT** | BLOCKED=0, SYNTAX=1, OPS=2 |
| `vyos-r1` | `vyos` | `branch-edge` | 6 | **NON-COMPLIANT** | BLOCKED=0, SYNTAX=5, OPS=1 |
| `vyos-r2` | `vyos` | `far-edge` | 7 | **NON-COMPLIANT** | BLOCKED=0, SYNTAX=1, OPS=1 |

## Device: `frr-core` (`frr`, `core`)

**Summary:** frr-core has six policy violations spanning BGP neighbor hardening, SSH listen-address restriction, remote syslog, and NTP synchronization. The BGP session to 10.23.0.2 is unauthenticated with no prefix limit or description, and the device accepts SSH on all interfaces while lacking centralized logging and time sync.

*LLM analysis: `qwen4-35b-a3b`, 59.31s, 3706 tokens*

### 1. [LOW] frr-core: BGP neighbor 10.23.0.2 must have a non-empty description

The BGP neighbor at 10.23.0.2 has no description, making it difficult for operators to identify the peer's purpose, location, or circuit during troubleshooting or audits.

**Proposed Remediation Commands (Review Before Applying):**
```text
vtysh -c 'configure terminal'
vtysh -c 'router bgp 65001'
vtysh -c 'neighbor 10.23.0.2 description peer-10.23.0.2-AS65002'
vtysh -c 'end'
vtysh -c 'write memory'
```

**Operational Notes:** Adjust the description string to match actual peer identification (e.g., peer name, circuit ID, or datacenter). This change is non-disruptive.

### 2. [HIGH] frr-core: BGP neighbor 10.23.0.2 must have maximum_prefix configured as an integer

No maximum-prefix limit is set on the BGP session to 10.23.0.2. Without this guardrail, a misconfigured or compromised peer could flood the routing table with routes, causing memory exhaustion or route instability on the core router.

**Proposed Remediation Commands (Review Before Applying):**
```text
vtysh -c 'configure terminal'
vtysh -c 'router bgp 65001'
vtysh -c 'neighbor 10.23.0.2 maximum-prefix 10000'
vtysh -c 'end'
vtysh -c 'write memory'
```

**Validator Warnings:**
- `[SYNTAX_WARNING:FRR_AF_CONTEXT]` `vtysh -c 'neighbor 10.23.0.2 maximum-prefix 10000'` — In FRR, 'neighbor <ip> maximum-prefix <n>' must be applied under 'address-family ipv4 unicast'.

**Operational Notes:** Coordinate with the peer operator (AS 65002) to confirm the expected route count before applying. If the peer currently sends more than 10000 prefixes, the session will tear down. Start with a generous limit and tighten after observing actual prefix counts. Consider adding 'warning-only' initially if needed.

### 3. [HIGH] frr-core: BGP neighbor 10.23.0.2 must have session authentication enabled (has_password must be true)

The BGP session to 10.23.0.2 has no TCP MD5 authentication. An attacker on the same segment could inject or hijack BGP routes, redirecting traffic through the core router.

**Proposed Remediation Commands (Review Before Applying):**
```text
vtysh -c 'configure terminal'
vtysh -c 'router bgp 65001'
vtysh -c 'neighbor 10.23.0.2 password ChangeMe-Lab-BgpKey'
vtysh -c 'end'
vtysh -c 'write memory'
```

**Operational Notes:** The matching password must be configured on the peer (AS 65002) simultaneously or the BGP session will drop. Schedule a maintenance window and coordinate with the peer operator. Apply on both sides within the same change window to minimize session downtime.

### 4. [MEDIUM] frr-core: logging.remote_syslog_hosts must contain at least one remote syslog collector

No remote syslog collector is configured. All logs remain local only, meaning they are lost on device failure or compromise and cannot be correlated with other network events in a SIEM.

**Proposed Remediation Commands (Review Before Applying):**
```text
sudo sed -i 's/^#\?\*\.\* @@.*//g' /etc/rsyslog.d/50-default.conf
echo '*.info /var/log/frr-remote.log' | sudo tee /etc/rsyslog.d/90-remote-syslog.conf
echo 'auth,authpriv.* @@10.20.0.50:514' | sudo tee -a /etc/rsyslog.d/90-remote-syslog.conf
echo 'local0.* @@10.20.0.50:514' | sudo tee -a /etc/rsyslog.d/90-remote-syslog.conf
sudo systemctl restart rsyslog
```

**Operational Notes:** Verify that the syslog server at 10.20.0.50 is reachable on port 514 (TCP or UDP) before restarting rsyslog. Test with 'logger -p local0.info test-message' and confirm receipt on the collector.

### 5. [MEDIUM] frr-core: ntp.servers must contain at least one NTP server for time synchronization

No NTP server is configured, so the device clock may drift. Inaccurate timestamps undermine log correlation, BGP session timing, certificate validation, and forensic analysis.

**Proposed Remediation Commands (Review Before Applying):**
```text
sudo sed -i 's/^#\?NTP=.*//g' /etc/systemd/timesyncd.conf
echo 'NTP=10.20.0.50' | sudo tee -a /etc/systemd/timesyncd.conf
sudo systemctl enable systemd-timesyncd
sudo systemctl restart systemd-timesyncd
timedatectl set-ntp true
```

**Operational Notes:** Confirm that 10.20.0.50 is reachable and serving NTP (port 123/UDP). Verify sync with 'timedatectl status' after restart. If chrony is preferred, install it with 'sudo apt install chrony' and configure /etc/chrony/chrony.conf instead.

### 6. [HIGH] frr-core: ssh.listen_addresses must contain the management_ip 10.12.0.2

SSH is not bound to the designated management IP (10.12.0.2). The device is currently listening on all interfaces (0.0.0.0), exposing SSH on every network segment including potentially untrusted ones.

**Proposed Remediation Commands (Review Before Applying):**
```text
sudo sed -i 's/^#\?ListenAddress .*/ListenAddress 10.12.0.2/' /etc/ssh/sshd_config
sudo systemctl restart sshd
```

**Validator Warnings:**
- `[OPERATIONAL_WARNING:SSHD_VALIDATE_FIRST]` `sudo systemctl restart sshd` — Run 'sudo sshd -t' before reloading/restarting sshd to prevent lockout.

**Operational Notes:** Ensure you have console or out-of-band access before restarting sshd. Verify that 10.12.0.2 is assigned to an active interface with 'ip addr show'. Test SSH connectivity to 10.12.0.2:22 from the management network before closing the current session.

### 7. [HIGH] frr-core: ssh.listen_addresses must not contain wildcard address 0.0.0.0

SSH is bound to 0.0.0.0, accepting connections on every interface. This violates the management-plane restriction and exposes the SSH daemon on data-plane or transit interfaces where it should not be reachable.

**Proposed Remediation Commands (Review Before Applying):**
```text
sudo sed -i '/^ListenAddress 0\.0\.0\.0/d' /etc/ssh/sshd_config
sudo sed -i '/^#ListenAddress 0\.0\.0\.0/d' /etc/ssh/sshd_config
echo 'ListenAddress 10.12.0.2' | sudo tee -a /etc/ssh/sshd_config
sudo systemctl restart sshd
```

**Validator Warnings:**
- `[OPERATIONAL_WARNING:SSHD_VALIDATE_FIRST]` `sudo systemctl restart sshd` — Run 'sudo sshd -t' before reloading/restarting sshd to prevent lockout.

**Operational Notes:** This is the same root cause as the previous finding. Apply both fixes together. Confirm no other ListenAddress lines remain besides 10.12.0.2. Validate with 'ss -tlnp | grep :22' that sshd is bound only to 10.12.0.2:22.

## Device: `vyos-r1` (`vyos`, `branch-edge`)

**Summary:** vyos-r1 is a branch-edge router with six active policy violations spanning firewall, logging, time sync, SSH access control, and insecure management services. The WAN input firewall defaulting to accept and the absence of remote syslog/NTP are the most critical gaps, as they expose the device to unsolicited inbound traffic and eliminate audit-trail visibility.

*LLM analysis: `qwen4-35b-a3b`, 43.16s, 3131 tokens*

### 1. [HIGH] vyos-r1: WAN input firewall default action must be "drop" on edge routers

The WAN-facing interface (eth1) currently accepts all inbound traffic by default. On a branch-edge router this means any host on the internet or untrusted segment can reach management and routing services unless an explicit rule blocks them. The existing rule 10 only permits established/related flows; everything else falls through to the default accept, which violates the edge-router baseline.

**Proposed Remediation Commands (Review Before Applying):**
```text
set firewall WAN_IN default-action drop
set firewall WAN_IN description 'Default deny inbound on WAN'
```

**Validator Warnings:**
- `[OPERATIONAL_WARNING:FIREWALL_LOCKOUT_RISK]` `set firewall WAN_IN default-action drop` — Sets default-action drop without explicit accept rules in the same command set; ensure established/related, management SSH, OSPF/BGP, and loopback accepts exist first.

**Operational Notes:** Apply this change during a maintenance window. Before committing, verify that rule 10 (established/related) is still present so existing sessions are not torn down. If remote management is needed from the WAN side, add an explicit accept rule for the management IP first, then change the default action. Use `save` and keep a rollback snapshot.

### 2. [MEDIUM] vyos-r1: logging.remote_syslog_hosts must contain at least one remote syslog collector

No remote syslog collector is configured, so all logs stay local on the router's flash/disk. If the device is compromised or rebooted, forensic evidence is lost. The lab baseline requires every router to forward logs to the central collector at 10.20.0.50 for centralized auditing and alerting.

**Proposed Remediation Commands (Review Before Applying):**
```text
set system syslog global facility all level notice
set system syslog global facility local0 level debug
set system syslog global facility kern level notice
set system syslog host 10.20.0.50 facility all level notice
set system syslog host 10.20.0.50 facility local0 level debug
set system syslog host 10.20.0.50 facility kern level notice
```

**Validator Warnings:**
- `[SYNTAX_WARNING:VYOS_1_4_SYSLOG_SYNTAX]` `set system syslog host 10.20.0.50 facility all level notice` — Legacy VyOS 1.4 syslog syntax ('set system syslog host ...'). VyOS 1.5 uses 'set system syslog remote <ip> ...'.
- `[SYNTAX_WARNING:VYOS_1_4_SYSLOG_SYNTAX]` `set system syslog host 10.20.0.50 facility local0 level debug` — Legacy VyOS 1.4 syslog syntax ('set system syslog host ...'). VyOS 1.5 uses 'set system syslog remote <ip> ...'.
- `[SYNTAX_WARNING:VYOS_1_4_SYSLOG_SYNTAX]` `set system syslog host 10.20.0.50 facility kern level notice` — Legacy VyOS 1.4 syslog syntax ('set system syslog host ...'). VyOS 1.5 uses 'set system syslog remote <ip> ...'.

**Operational Notes:** Confirm that 10.20.0.50 is reachable over the management network (10.20.0.0/24) before committing. Test with `show system syslog` and trigger a test log entry. No routing impact expected.

### 3. [MEDIUM] vyos-r1: ntp.servers must contain at least one NTP server for time synchronization

No NTP server is configured, so the router's clock will drift over time. Inaccurate timestamps make log correlation, certificate validation, and routing-event sequencing unreliable. The lab baseline mandates at least one NTP source on every device.

**Proposed Remediation Commands (Review Before Applying):**
```text
set system ntp server 10.20.0.50
set system ntp allowed-subnet 10.20.0.0/24
```

**Validator Warnings:**
- `[SYNTAX_WARNING:VYOS_1_4_NTP_SYNTAX]` `set system ntp server 10.20.0.50` — Legacy VyOS 1.4 NTP syntax ('system ntp ...'). VyOS 1.5 uses 'set service ntp server <ip>'.
- `[SYNTAX_WARNING:VYOS_1_4_NTP_SYNTAX]` `set system ntp allowed-subnet 10.20.0.0/24` — Legacy VyOS 1.4 NTP syntax ('system ntp ...'). VyOS 1.5 uses 'set service ntp server <ip>'.

**Operational Notes:** Verify that 10.20.0.50 is running an NTP service and is reachable from the management subnet. After committing, run `show system ntp` to confirm the server is in sync. No routing impact expected.

### 4. [HIGH] vyos-r1: ssh.listen_addresses must be non-empty and contain the management_ip

SSH is enabled but has no listen-address restriction, meaning it binds to all interfaces (0.0.0.0/::). On a branch-edge router this exposes the SSH daemon on the WAN interface, giving an attacker a direct path to attempt credential-based logins. The baseline requires SSH to listen only on the designated management IP (10.20.0.1).

**Proposed Remediation Commands (Review Before Applying):**
```text
set service ssh listen-address 10.20.0.1
```

**Operational Notes:** Ensure you have an out-of-band console or management-path access before committing. If you are currently connected via the WAN address, this change will drop your SSH session immediately. Connect via the management IP (10.20.0.1) or console before applying. After committing, verify with `show service ssh` that only 10.20.0.1 is listed.

### 5. [HIGH] vyos-r1: unauthenticated HTTP API management must be disabled (insecure_services.http_api_enabled must be false)

The HTTP API management interface is enabled, which typically allows unauthenticated or weakly authenticated programmatic access to the router's configuration and operational state. On an edge router this is a significant attack surfaceâAPI endpoints can leak credentials, allow configuration changes, or expose topology details.

**Proposed Remediation Commands (Review Before Applying):**
```text
delete service rest-api
set service https disable
```

**Operational Notes:** If any automation or monitoring tooling currently uses the REST API, migrate it to SSH-based configuration management or mutual-TLS HTTPS before disabling. Verify no downstream integrations break. Check `show service rest-api` and `show service https` before and after.

### 6. [HIGH] vyos-r1: unencrypted HTTP management must be disabled (insecure_services.http_mgmt_enabled must be false)

Plain-text HTTP management is enabled, meaning administrative traffic (including credentials and configuration data) is sent unencrypted over the network. Any host on the management or WAN segment can sniff this traffic with a packet capture. The baseline requires all management traffic to use encrypted protocols (SSH/HTTPS).

**Proposed Remediation Commands (Review Before Applying):**
```text
set service http disable
set service https disable
```

**Operational Notes:** Ensure SSH is fully functional and reachable on the management IP before disabling HTTP. If the VyOS web GUI was the primary management interface, confirm operators have SSH access and are comfortable with CLI or have an alternative HTTPS setup with valid certificates. Test connectivity after the change.

## Device: `vyos-r2` (`vyos`, `far-edge`)

**Summary:** vyos-r2 has seven policy violations spanning BGP hardening, WAN firewall posture, logging, NTP, and SSH access control. The most critical issues are the WAN input firewall defaulting to accept and the unauthenticated BGP session, both of which expose the far-edge to unfiltered inbound traffic and BGP hijacking.

*LLM analysis: `qwen4-35b-a3b`, 43.85s, 3228 tokens*

### 1. [LOW] vyos-r2: BGP neighbor 10.23.0.1 must have a non-empty description

The BGP neighbor at 10.23.0.1 has no description, making it difficult for engineers to identify the peer or circuit during troubleshooting or audits. A description provides essential operational context.

**Proposed Remediation Commands (Review Before Applying):**
```text
set protocols bgp neighbor 10.23.0.1 description 'Peer-to-core link to frr-core (AS65001)'
```

**Operational Notes:** This is a purely informational change with no traffic impact. Safe to apply at any time.

### 2. [MEDIUM] vyos-r2: BGP neighbor 10.23.0.1 must have maximum_prefix configured as an integer

No maximum-prefix limit is set on the BGP session to 10.23.0.1. Without this limit, a misconfigured or compromised peer could flood the routing table with routes, causing memory exhaustion or route instability. The baseline requires a value between 1 and 10000.

**Proposed Remediation Commands (Review Before Applying):**
```text
set protocols bgp neighbor 10.23.0.1 address-family ipv4 unicast maximum-prefix 1000
```

**Operational Notes:** Coordinate with the peer operator (AS65001) to confirm the expected route count before applying. If the peer currently advertises more than 1000 prefixes, the session will tear down. Start with a generous limit and tune after observing actual prefix counts.

### 3. [HIGH] vyos-r2: BGP neighbor 10.23.0.1 must have session authentication enabled (has_password must be true)

The BGP session to 10.23.0.1 has no MD5/TCP authentication. An attacker on the same segment could inject a rogue BGP session or hijack the existing one, redirecting traffic through malicious paths. This is a critical control for edge routers.

**Proposed Remediation Commands (Review Before Applying):**
```text
set protocols bgp neighbor 10.23.0.1 password 'ChangeMe-Lab-BgpKey'
```

**Operational Notes:** Both sides of the BGP peering must be configured with the same password simultaneously, or the session will drop. Coordinate a maintenance window with the peer operator (AS65001) and apply on both routers in the same change window. Have console access ready on both devices in case the session fails to re-establish.

### 4. [HIGH] vyos-r2: WAN input firewall default action must be "drop" on edge routers

The WAN-facing input firewall on eth1 defaults to 'accept', meaning any unsolicited inbound traffic from the WAN is allowed through unless explicitly blocked. This violates the edge-router security baseline and exposes management services and internal networks to external attacks.

**Proposed Remediation Commands (Review Before Applying):**
```text
set firewall input default-action drop
```

**Validator Warnings:**
- `[OPERATIONAL_WARNING:FIREWALL_LOCKOUT_RISK]` `set firewall input default-action drop` — Sets default-action drop without explicit accept rules in the same command set; ensure established/related, management SSH, OSPF/BGP, and loopback accepts exist first.

**Operational Notes:** Changing the default action to drop will immediately block all inbound WAN traffic not matched by an explicit accept rule. The existing rule 10 (established/related) will preserve current sessions, but new inbound connectionsâincluding SSH from the WANâwill be blocked. Ensure management access is via the management interface (10.23.0.2) and not through the WAN. Apply during a maintenance window and verify reachability after the change.

### 5. [MEDIUM] vyos-r2: logging.remote_syslog_hosts must contain at least one remote syslog collector

No remote syslog collector is configured, so all logs remain only on the local device. If the router is compromised or fails, logs are lost and forensic analysis becomes impossible. Centralized logging is required for security auditing and incident response.

**Proposed Remediation Commands (Review Before Applying):**
```text
set system syslog remote-host 10.20.0.50
```

**Operational Notes:** Verify that the syslog server at 10.20.0.50 is reachable from this device and accepting connections on port 514/udp. No traffic disruption expected from this change.

### 6. [MEDIUM] vyos-r2: ntp.servers must contain at least one NTP server for time synchronization

No NTP server is configured, so the router's clock will drift over time. Inaccurate timestamps undermine log correlation, certificate validation, BGP route timestamps, and security audit trails. Time synchronization is a foundational requirement.

**Proposed Remediation Commands (Review Before Applying):**
```text
set system ntp server 10.20.0.50
```

**Validator Warnings:**
- `[SYNTAX_WARNING:VYOS_1_4_NTP_SYNTAX]` `set system ntp server 10.20.0.50` — Legacy VyOS 1.4 NTP syntax ('system ntp ...'). VyOS 1.5 uses 'set service ntp server <ip>'.

**Operational Notes:** Ensure the NTP server at 10.20.0.50 is reachable and serving time. After applying, verify synchronization with 'show ntp associations'. No traffic disruption expected.

### 7. [HIGH] vyos-r2: ssh.listen_addresses must be non-empty and contain the management_ip

SSH is enabled but has no listen-address restriction, meaning it may bind to all interfaces (including the WAN). This exposes the management plane to untrusted networks. SSH must listen only on the designated management IP (10.23.0.2) to prevent unauthorized remote access via the WAN.

**Proposed Remediation Commands (Review Before Applying):**
```text
set service ssh listen-address 10.23.0.2
```

**Operational Notes:** After applying this change, SSH will only be reachable via 10.23.0.2. Ensure you have management access through that address before committing. If you are currently connected via the WAN interface, you will be locked out. Use out-of-band console access or verify management-path reachability first.

---
**Reminder:** This tool is audit-only and never modifies routers automatically. Apply approved changes through the Git CI/CD compliance gate.
