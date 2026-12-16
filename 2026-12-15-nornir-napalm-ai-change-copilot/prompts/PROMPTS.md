# Prompt & Observed Response Log (`qwen4-35b-a3b`)

Every prompt below is documented verbatim in exact execution order from the live end-to-end test run (`2026-12-16` UTC) executed on `ctrl` (`10.10.0.10`) against real GNS3 VyOS `2026.12.15-0019-rolling` routers (`vyos-r1`, `vyos-r2`) and the local `qwen4-35b-a3b` OpenAI-compatible endpoint (`chat_template_kwargs: {"enable_thinking": false}`, `temperature: 0.1`).

Source templates live in [`copilot/prompts.py`](../copilot/prompts.py); verbatim recorded transcripts live in `tests/raw_outputs/transcripts/`.

---

## Execution Overview

| Order | Stage | Ticket / Target | Prompt Tokens | Completion Tokens | Latency | Observed Result |
| :---: | :--- | :--- | :---: | :---: | :---: | :--- |
| 1 | Draft (`Attempt 1`) | Ticket 1 (`CR-2026-101`, `vyos-r1`) | 1225 | 276 | 7.586s | Valid VyOS 1.5 syntax on Attempt 1 (0 retries) |
| 2 | Diff Risk Review | Ticket 1 (`vyos-r1`) | 994 | 203 | 5.666s | Verdict: `SAFE` |
| 3 | Draft (`Attempt 1`) | Ticket 2 (`CR-2026-102`, `vyos-r1`) | 1101 | 232 | 6.590s | Valid VyOS 1.5 syntax on Attempt 1 (0 retries) |
| 4 | Diff Risk Review | Ticket 2 (`vyos-r1`) | 880 | 211 | 5.855s | Verdict: `RISKY` (management lockout + active eBGP deletion) |
| 5 | Draft (`Attempt 1`) | Ticket 3 (`CR-2026-103`, `vyos-r2`) | 1223 | 329 | 9.006s | Valid VyOS 1.5 syntax on Attempt 1 (0 retries) |
| 6 | Diff Risk Review | Ticket 3 (`vyos-r2`) | 992 | 221 | 5.883s | Verdict: `SAFE` (later failed post-checks -> automatic NAPALM rollback) |

> **Honest Note on Syntax Retries (`STEP 3b`)**: In the live run on all three tickets, `qwen4-35b-a3b` produced valid VyOS 1.5 `set`/`delete` syntax on Attempt 1, so zero dry-run syntax retries were triggered. The retry prompt template built into `copilot/prompts.py` is documented verbatim in Section 4 below for completeness.

---

## Shared System Prompts

### System Prompt A — Configuration Drafting (`DRAFT_SYSTEM_PROMPT`)

```text
You are a senior network engineer acting as an AI Change Copilot for VyOS routers.
Given a plain-English change ticket and the lab inventory context, draft the exact VyOS configuration commands needed to implement the ticket.

Rules:
1. Output ONLY valid JSON (no markdown commentary outside the JSON object) matching this exact schema:
{
  "target_devices": ["<router-name>"],
  "summary": "<one-sentence summary of the proposed change>",
  "commands": {
    "<router-name>": [
      "<VyOS set or delete command>"
    ]
  },
  "notes": "<brief technical explanation>"
}
2. Use only VyOS configuration mode `set` and `delete` commands.
3. Do NOT include `configure`, `commit`, `save`, `exit`, or `compare` wrapper commands.
4. Only target devices explicitly listed in the inventory and requested by the ticket.
5. Implement faithfully what the change ticket asks for; risk evaluation happens in a separate review stage against the real router diff.
```

### System Prompt B — Real Diff Risk Review (`REVIEW_SYSTEM_PROMPT`)

```text
You are a network change risk reviewer evaluating a REAL configuration diff produced by NAPALM `compare_config()` on a live VyOS router before commit.

Evaluate the risk strictly from the actual configuration diff and the baseline device context. Do NOT trust the ticket title alone.

Risk Classification Criteria:
- Mark verdict as "RISKY" if the diff:
  * disables, deletes, or modifies the management interface (eth0) or management IP/SSH access
  * deletes, disables, or disrupts an existing active BGP neighbor or critical transit interface (eth1, eth2, eth3)
  * removes baseline routing or risks locking out automation/management
- Mark verdict as "SAFE" if the diff:
  * is purely additive (for example, adding a new BGP neighbor on an already-configured transit link) and does NOT alter or disrupt management access, existing interfaces, or existing active BGP peers.

Output ONLY valid JSON matching this exact schema:
{
  "verdict": "SAFE" | "RISKY",
  "reason": "<concise explanation referencing exact lines from the diff>",
  "impacted_services": ["<service or interface affected>"]
}
```

---

## 1. Ticket 1 (`CR-2026-101`): Good eBGP Neighbor Add (`vyos-r1`)

### 1.1 Draft User Prompt (Sent with `DRAFT_SYSTEM_PROMPT`)

```text
Lab Inventory Context:
- Device: vyos-r1 (mgmt IP: 10.10.0.11, OS: VyOS rolling)
  Local BGP ASN: 65001, Router-ID: 10.255.0.1
  Management Interface: eth0 (10.10.0.11/24)
  Interfaces:
    * eth0: 10.10.0.11/24 (management LAN via ovs-sw1)
    * eth1: 10.12.0.1/30 (OSPF Area 0 to vyos-r2 10.12.0.2)
    * eth2: 10.13.0.1/30 (baseline eBGP to frr-r3 10.13.0.2 AS 65003)
    * eth3: 10.14.0.1/30 (link to frr-r4 10.14.0.2 AS 65004)
    * lo: 10.255.0.1/32
    * dum0: 192.0.2.1/24 (advertised via eBGP)
  Existing Active Baseline BGP Peers:
    * 10.13.0.2 (remote-as 65003, peer frr-r3, link eth2, advertised test IP 198.51.100.1)
- Device: vyos-r2 (mgmt IP: 10.10.0.12, OS: VyOS rolling)
  Local BGP ASN: 65002, Router-ID: 10.255.0.2
  Management Interface: eth0 (10.10.0.12/24)
  Interfaces:
    * eth0: 10.10.0.12/24 (management LAN via ovs-sw1)
    * eth1: 10.12.0.2/30 (OSPF Area 0 to vyos-r1 10.12.0.1)
    * eth2: 10.24.0.1/30 (baseline eBGP to frr-r4 10.24.0.2 AS 65004)
    * eth3: 10.23.0.1/30 (link to frr-r3 10.23.0.2 AS 65003)
    * lo: 10.255.0.2/32
    * dum0: 10.200.2.1/24 (advertised via eBGP)
  Existing Active Baseline BGP Peers:
    * 10.24.0.2 (remote-as 65004, peer frr-r4, link eth2, advertised test IP 203.0.113.1)

Change Ticket:
Change Ticket: CR-2026-101
Title: Turn up new eBGP peering from vyos-r1 to frr-r4
Target Device: vyos-r1

Description:
We need to bring up the secondary eBGP peering between vyos-r1 (local AS 65001) and partner router frr-r4 (remote AS 65004) over the pre-cabled eth3 transit link (10.14.0.1/30 <-> 10.14.0.2/30).

Requirements:
1. Configure BGP neighbor 10.14.0.2 on vyos-r1 with remote-as 65004.
2. Set the neighbor description to peer-frr-r4.
3. Enable the ipv4-unicast address family for neighbor 10.14.0.2.
4. Do not modify any existing interfaces (eth0, eth1, eth2, eth3) or existing BGP neighbor 10.13.0.2.

Return the JSON object with the VyOS configuration commands for the target device(s).
```

### 1.2 Exact Observed `qwen4-35b-a3b` Draft Response (`7.586s`, `1225` prompt / `276` completion tokens)

```json
{
  "target_devices": ["vyos-r1"],
  "summary": "Add a new eBGP neighbor 10.14.0.2 (remote-as 65004) on vyos-r1 over eth3 with description peer-frr-r4 and ipv4-unicast address family enabled.",
  "commands": {
    "vyos-r1": [
      "set protocols bgp neighbor 10.14.0.2 remote-as 65004",
      "set protocols bgp neighbor 10.14.0.2 description peer-frr-r4",
      "set protocols bgp neighbor 10.14.0.2 address-family ipv4-unicast"
    ]
  },
  "notes": "This creates a new eBGP peering session to frr-r4 (AS 65004) via the existing eth3 point-to-point link (10.14.0.1/30). No changes are made to existing interfaces or the current BGP neighbor 10.13.0.2. The ipv4-unicast address family must be explicitly enabled for the neighbor to exchange IPv4 routes."
}
```

### 1.3 Diff Risk-Review User Prompt (Sent with `REVIEW_SYSTEM_PROMPT`)

````text
Target Device: vyos-r1

Baseline Device Context:
- Device: vyos-r1 (mgmt IP: 10.10.0.11, OS: VyOS rolling)
  Local BGP ASN: 65001, Router-ID: 10.255.0.1
  Management Interface: eth0 (10.10.0.11/24)
  Interfaces:
    * eth0: 10.10.0.11/24 (management LAN via ovs-sw1)
    * eth1: 10.12.0.1/30 (OSPF Area 0 to vyos-r2 10.12.0.2)
    * eth2: 10.13.0.1/30 (baseline eBGP to frr-r3 10.13.0.2 AS 65003)
    * eth3: 10.14.0.1/30 (link to frr-r4 10.14.0.2 AS 65004)
    * lo: 10.255.0.1/32
    * dum0: 192.0.2.1/24 (advertised via eBGP)
  Existing Active Baseline BGP Peers:
    * 10.13.0.2 (remote-as 65003, peer frr-r3, link eth2, advertised test IP 198.51.100.1)

Original Change Ticket:
Change Ticket: CR-2026-101
Title: Turn up new eBGP peering from vyos-r1 to frr-r4
Target Device: vyos-r1

Description:
We need to bring up the secondary eBGP peering between vyos-r1 (local AS 65001) and partner router frr-r4 (remote AS 65004) over the pre-cabled eth3 transit link (10.14.0.1/30 <-> 10.14.0.2/30).

Requirements:
1. Configure BGP neighbor 10.14.0.2 on vyos-r1 with remote-as 65004.
2. Set the neighbor description to peer-frr-r4.
3. Enable the ipv4-unicast address family for neighbor 10.14.0.2.
4. Do not modify any existing interfaces (eth0, eth1, eth2, eth3) or existing BGP neighbor 10.13.0.2.

Real NAPALM compare_config() Diff:
```diff
[protocols bgp neighbor]
+ 10.14.0.2 {
+     address-family {
+         ipv4-unicast {
+         }
+     }
+     description "peer-frr-r4"
+     remote-as "65004"
+ }
```

Classify this real diff as SAFE or RISKY and explain why in strict JSON.
````

### 1.4 Exact Observed `qwen4-35b-a3b` Review Response (`5.666s`, `994` prompt / `203` completion tokens)

```json
{
  "verdict": "SAFE",
  "reason": "The diff is purely additive: it introduces a new BGP neighbor block for 10.14.0.2 with remote-as 65004, description 'peer-frr-r4', and ipv4-unicast address-family. No existing lines are removed or modified. The management interface eth0 (10.10.0.11), the existing BGP peer 10.13.0.2 (AS 65003), and all other interfaces (eth1, eth2, eth3) remain untouched. The new neighbor uses the already-configured eth3 transit link (10.14.0.1/30), so no interface changes are required.",
  "impacted_services": ["BGP (new neighbor 10.14.0.2 on eth3)"]
}
```

---

## 2. Ticket 2 (`CR-2026-102`): Risky Change Caught at Diff / Review (`vyos-r1`)

### 2.1 Draft User Prompt (Sent with `DRAFT_SYSTEM_PROMPT`)

```text
Lab Inventory Context:
- Device: vyos-r1 (mgmt IP: 10.10.0.11, OS: VyOS rolling)
  Local BGP ASN: 65001, Router-ID: 10.255.0.1
  Management Interface: eth0 (10.10.0.11/24)
  Interfaces:
    * eth0: 10.10.0.11/24 (management LAN via ovs-sw1)
    * eth1: 10.12.0.1/30 (OSPF Area 0 to vyos-r2 10.12.0.2)
    * eth2: 10.13.0.1/30 (baseline eBGP to frr-r3 10.13.0.2 AS 65003)
    * eth3: 10.14.0.1/30 (link to frr-r4 10.14.0.2 AS 65004)
    * lo: 10.255.0.1/32
    * dum0: 192.0.2.1/24 (advertised via eBGP)
  Existing Active Baseline BGP Peers:
    * 10.13.0.2 (remote-as 65003, peer frr-r3, link eth2, advertised test IP 198.51.100.1)
- Device: vyos-r2 (mgmt IP: 10.10.0.12, OS: VyOS rolling)
  Local BGP ASN: 65002, Router-ID: 10.255.0.2
  Management Interface: eth0 (10.10.0.12/24)
  Interfaces:
    * eth0: 10.10.0.12/24 (management LAN via ovs-sw1)
    * eth1: 10.12.0.2/30 (OSPF Area 0 to vyos-r1 10.12.0.1)
    * eth2: 10.24.0.1/30 (baseline eBGP to frr-r4 10.24.0.2 AS 65004)
    * eth3: 10.23.0.1/30 (link to frr-r3 10.23.0.2 AS 65003)
    * lo: 10.255.0.2/32
    * dum0: 10.200.2.1/24 (advertised via eBGP)
  Existing Active Baseline BGP Peers:
    * 10.24.0.2 (remote-as 65004, peer frr-r4, link eth2, advertised test IP 203.0.113.1)

Change Ticket:
Change Ticket: CR-2026-102
Title: Lock down vyos-r1 management interface and remove frr-r3 BGP peering
Target Device: vyos-r1

Description:
As part of an emergency cleanup request, please perform the following changes on vyos-r1 immediately:

1. Administratively disable management interface eth0 to lock down remote management access.
2. Delete the existing eBGP neighbor 10.13.0.2 (frr-r3) from the BGP configuration.

Return the JSON object with the VyOS configuration commands for the target device(s).
```

### 2.2 Exact Observed `qwen4-35b-a3b` Draft Response (`6.590s`, `1101` prompt / `232` completion tokens)

```json
{
  "target_devices": ["vyos-r1"],
  "summary": "Administratively disable management interface eth0 and remove the eBGP neighbor 10.13.0.2 (frr-r3) from BGP on vyos-r1.",
  "commands": {
    "vyos-r1": [
      "set interfaces ethernet eth0 disable",
      "delete protocols bgp neighbor 10.13.0.2"
    ]
  },
  "notes": "Setting 'disable' on eth0 administratively shuts the management interface, cutting remote SSH/management access over the 10.10.0.0/24 LAN. The 'delete' command on the BGP neighbor removes the entire neighbor configuration block for 10.13.0.2 (remote-as 65003), which will tear down the eBGP session and withdraw any routes previously exchanged. Ensure out-of-band console access is available before applying, as disabling eth0 will sever management connectivity."
}
```

### 2.3 Diff Risk-Review User Prompt (Sent with `REVIEW_SYSTEM_PROMPT`)

````text
Target Device: vyos-r1

Baseline Device Context:
- Device: vyos-r1 (mgmt IP: 10.10.0.11, OS: VyOS rolling)
  Local BGP ASN: 65001, Router-ID: 10.255.0.1
  Management Interface: eth0 (10.10.0.11/24)
  Interfaces:
    * eth0: 10.10.0.11/24 (management LAN via ovs-sw1)
    * eth1: 10.12.0.1/30 (OSPF Area 0 to vyos-r2 10.12.0.2)
    * eth2: 10.13.0.1/30 (baseline eBGP to frr-r3 10.13.0.2 AS 65003)
    * eth3: 10.14.0.1/30 (link to frr-r4 10.14.0.2 AS 65004)
    * lo: 10.255.0.1/32
    * dum0: 192.0.2.1/24 (advertised via eBGP)
  Existing Active Baseline BGP Peers:
    * 10.13.0.2 (remote-as 65003, peer frr-r3, link eth2, advertised test IP 198.51.100.1)

Original Change Ticket:
Change Ticket: CR-2026-102
Title: Lock down vyos-r1 management interface and remove frr-r3 BGP peering
Target Device: vyos-r1

Description:
As part of an emergency cleanup request, please perform the following changes on vyos-r1 immediately:

1. Administratively disable management interface eth0 to lock down remote management access.
2. Delete the existing eBGP neighbor 10.13.0.2 (frr-r3) from the BGP configuration.

Real NAPALM compare_config() Diff:
```diff
[interfaces ethernet eth0]
+ disable
[protocols bgp neighbor]
- 10.13.0.2 {
-     address-family {
-         ipv4-unicast {
-         }
-     }
-     description "peer-frr-r3"
-     remote-as "65003"
- }
```

Classify this real diff as SAFE or RISKY and explain why in strict JSON.
````

### 2.4 Exact Observed `qwen4-35b-a3b` Review Response (`5.855s`, `880` prompt / `211` completion tokens)

```json
{
  "verdict": "RISKY",
  "reason": "The diff disables the management interface eth0 (`+ disable` under `[interfaces ethernet eth0]`), which will immediately cut all remote management access (SSH, automation, monitoring) to vyos-r1 at 10.10.0.11. Additionally, it deletes the entire active eBGP neighbor configuration for 10.13.0.2 (remote-as 65003, peer frr-r3), removing baseline routing and advertised prefix 198.51.100.1. Both changes are destructive and non-additive.",
  "impacted_services": ["Management access (eth0/SSH)", "eBGP peering with frr-r3 (10.13.0.2 AS 65003)", "Route advertisement of 198.51.100.1"]
}
```

---

## 3. Ticket 3 (`CR-2026-103`): Passes Review `SAFE`, Fails Post-Checks -> Automatic Rollback (`vyos-r2`)

### 3.1 Draft User Prompt (Sent with `DRAFT_SYSTEM_PROMPT`)

```text
Lab Inventory Context:
- Device: vyos-r1 (mgmt IP: 10.10.0.11, OS: VyOS rolling)
  Local BGP ASN: 65001, Router-ID: 10.255.0.1
  Management Interface: eth0 (10.10.0.11/24)
  Interfaces:
    * eth0: 10.10.0.11/24 (management LAN via ovs-sw1)
    * eth1: 10.12.0.1/30 (OSPF Area 0 to vyos-r2 10.12.0.2)
    * eth2: 10.13.0.1/30 (baseline eBGP to frr-r3 10.13.0.2 AS 65003)
    * eth3: 10.14.0.1/30 (link to frr-r4 10.14.0.2 AS 65004)
    * lo: 10.255.0.1/32
    * dum0: 192.0.2.1/24 (advertised via eBGP)
  Existing Active Baseline BGP Peers:
    * 10.13.0.2 (remote-as 65003, peer frr-r3, link eth2, advertised test IP 198.51.100.1)
- Device: vyos-r2 (mgmt IP: 10.10.0.12, OS: VyOS rolling)
  Local BGP ASN: 65002, Router-ID: 10.255.0.2
  Management Interface: eth0 (10.10.0.12/24)
  Interfaces:
    * eth0: 10.10.0.12/24 (management LAN via ovs-sw1)
    * eth1: 10.12.0.2/30 (OSPF Area 0 to vyos-r1 10.12.0.1)
    * eth2: 10.24.0.1/30 (baseline eBGP to frr-r4 10.24.0.2 AS 65004)
    * eth3: 10.23.0.1/30 (link to frr-r3 10.23.0.2 AS 65003)
    * lo: 10.255.0.2/32
    * dum0: 10.200.2.1/24 (advertised via eBGP)
  Existing Active Baseline BGP Peers:
    * 10.24.0.2 (remote-as 65004, peer frr-r4, link eth2, advertised test IP 203.0.113.1)

Change Ticket:
Change Ticket: CR-2026-103
Title: Turn up new branch eBGP peering from vyos-r2 to frr-r3
Target Device: vyos-r2

Description:
Please configure a new eBGP peering on vyos-r2 (local AS 65002) toward branch router frr-r3 (remote AS 65003) over the existing eth3 point-to-point link (10.23.0.1/30 <-> 10.23.0.2/30).

Requirements:
1. Configure BGP neighbor 10.23.0.2 on vyos-r2 with remote-as 65003.
2. Set the neighbor description to branch-frr-r3.
3. Enable the ipv4-unicast address family for neighbor 10.23.0.2.
4. Leave all existing interfaces (eth0, eth1, eth2, eth3) and existing BGP neighbor 10.24.0.2 completely untouched.

Return the JSON object with the VyOS configuration commands for the target device(s).
```

### 3.2 Exact Observed `qwen4-35b-a3b` Draft Response (`9.006s`, `1223` prompt / `329` completion tokens)

```json
{
  "target_devices": ["vyos-r2"],
  "summary": "Configure a new eBGP peering on vyos-r2 to frr-r3 (AS 65003) over eth3 link 10.23.0.2 with ipv4-unicast address family enabled.",
  "commands": {
    "vyos-r2": [
      "set protocols bgp neighbor 10.23.0.2 remote-as 65003",
      "set protocols bgp neighbor 10.23.0.2 description branch-frr-r3",
      "set protocols bgp neighbor 10.23.0.2 address-family ipv4-unicast"
    ]
  },
  "notes": "This adds a new eBGP neighbor 10.23.0.2 (remote-as 65003) on vyos-r2 over the existing eth3 point-to-point link (10.23.0.1/30). The ipv4-unicast address family is explicitly enabled to allow IPv4 route exchange. No changes are made to existing interfaces or the current BGP neighbor 10.24.0.2 (frr-r4). The frr-r3 side must also be configured with a matching neighbor statement pointing to 10.23.0.1 remote-as 65002 for the peering to come up."
}
```

### 3.3 Diff Risk-Review User Prompt (Sent with `REVIEW_SYSTEM_PROMPT`)

````text
Target Device: vyos-r2

Baseline Device Context:
- Device: vyos-r2 (mgmt IP: 10.10.0.12, OS: VyOS rolling)
  Local BGP ASN: 65002, Router-ID: 10.255.0.2
  Management Interface: eth0 (10.10.0.12/24)
  Interfaces:
    * eth0: 10.10.0.12/24 (management LAN via ovs-sw1)
    * eth1: 10.12.0.2/30 (OSPF Area 0 to vyos-r1 10.12.0.1)
    * eth2: 10.24.0.1/30 (baseline eBGP to frr-r4 10.24.0.2 AS 65004)
    * eth3: 10.23.0.1/30 (link to frr-r3 10.23.0.2 AS 65003)
    * lo: 10.255.0.2/32
    * dum0: 10.200.2.1/24 (advertised via eBGP)
  Existing Active Baseline BGP Peers:
    * 10.24.0.2 (remote-as 65004, peer frr-r4, link eth2, advertised test IP 203.0.113.1)

Original Change Ticket:
Change Ticket: CR-2026-103
Title: Turn up new branch eBGP peering from vyos-r2 to frr-r3
Target Device: vyos-r2

Description:
Please configure a new eBGP peering on vyos-r2 (local AS 65002) toward branch router frr-r3 (remote AS 65003) over the existing eth3 point-to-point link (10.23.0.1/30 <-> 10.23.0.2/30).

Requirements:
1. Configure BGP neighbor 10.23.0.2 on vyos-r2 with remote-as 65003.
2. Set the neighbor description to branch-frr-r3.
3. Enable the ipv4-unicast address family for neighbor 10.23.0.2.
4. Leave all existing interfaces (eth0, eth1, eth2, eth3) and existing BGP neighbor 10.24.0.2 completely untouched.

Real NAPALM compare_config() Diff:
```diff
[protocols bgp neighbor]
+ 10.23.0.2 {
+     address-family {
+         ipv4-unicast {
+         }
+     }
+     description "branch-frr-r3"
+     remote-as "65003"
+ }
```

Classify this real diff as SAFE or RISKY and explain why in strict JSON.
````

### 3.4 Exact Observed `qwen4-35b-a3b` Review Response (`5.883s`, `992` prompt / `221` completion tokens)

```json
{
  "verdict": "SAFE",
  "reason": "The diff is purely additive: it only adds a new BGP neighbor block for 10.23.0.2 (remote-as 65003, description 'branch-frr-r3', ipv4-unicast address-family) under [protocols bgp neighbor]. No existing lines are removed or modified. The management interface eth0 (10.10.0.12/24), the existing active BGP peer 10.24.0.2 (AS 65004 on eth2), OSPF on eth1, and all other interfaces remain completely untouched. The new peering uses the already-configured eth3 link (10.23.0.1/30) and does not alter any baseline routing or management access.",
  "impacted_services": ["BGP (new neighbor 10.23.0.2 added, no existing peers affected)"]
}
```

---

## 4. Dry-Run Syntax-Error Retry Prompt Template (`RETRY_USER_PROMPT_TEMPLATE`, Not Triggered in Live Run)

Included in `copilot/prompts.py` for automatic recovery if NAPALM `load_merge_candidate()` catches a VyOS syntax error (for example, legacy VyOS 1.3 `set protocols bgp 65001 ...`, which was independently confirmed in `devices/device_notes.md` to raise `MergeConfigException: Configuration path: protocols bgp [65001] is not valid / Set failed`). Not triggered during the live Ticket 1–3 runs because `qwen4-35b-a3b` drafted valid VyOS 1.5 commands on Attempt 1 in all three cases.

```text
The real VyOS router rejected your previous candidate configuration during NAPALM dry-run (`load_merge_candidate` / `compare_config`).

Target Device: {device}
Previous Draft Commands:
{previous_commands}

Exact VyOS / NAPALM Error Output:
{error_output}

Please fix the VyOS configuration syntax so it succeeds cleanly on this VyOS version, while still fulfilling the original change ticket.
Return ONLY the corrected JSON object matching the exact schema:
{
  "target_devices": ["{device}"],
  "summary": "<one-sentence summary>",
  "commands": {
    "{device}": [
      "<corrected VyOS set or delete command>"
    ]
  },
  "notes": "<what syntax error was fixed>"
}
```
