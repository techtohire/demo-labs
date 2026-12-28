# OPA Conftest v0.71.1 Rego Policy-as-Code Network & Router Config Audit Gate Lab

- **Upstream Repository:** [open-policy-agent/conftest](https://github.com/open-policy-agent/conftest) (3,326★ at discovery, actively maintained — latest release `v0.71.1`, OPA `1.21.1`)
- **Category:** Open-Source Security Tools
- **GNS3 Project:** `ag-demo-conftest-opa-rego-network-policy-gate`

## Overview & Learning Objectives
Evaluating router, firewall, and infrastructure configurations with declarative **Open Policy Agent (OPA) Rego** rules lets security teams catch Telnet exposure, SSH password authentication, `0.0.0.0/0` management ACLs, and missing BGP GTSM TTL-security automatically in CI/CD or scheduled compliance sweeps. In this 4-node, 3-zone air-gapped GNS3 lab, you deploy **OPA Conftest `v0.71.1`** on `Policy-Auditor` to pull live router configuration JSON across `Mgmt-FRR-FW` from an authenticated `Router-Config-Agent (:8080)`, catch 4 Rego v1 policy violations in Phase 1, push hardened remediation and confirm 0 violations in Phase 2, and capture live wire PCAP proof with zero WAN leakage!

## Topology Diagram
![OPA Conftest Rego Network Policy Gate Topology](gns3/topology.png)

| Node | Template | Interfaces & IPs | Role |
|---|---|---|---|
| `Policy-Auditor` | `FRR - LabForge` | `eth0: 10.81.10.10/24` | OPA Conftest `v0.71.1` Rego v1 auditor & remediation client |
| `Mgmt-FRR-FW` | `FRR - LabForge` | `eth0: .10.1`, `eth1: 172.16.81.1`, `eth2: .30.1` | 3-zone `iptables-nft` default `FORWARD DROP` firewall & wire PCAP sensor |
| `Router-Config-Agent` | `FRR - LabForge` | `eth0: 172.16.81.10/24` | Authenticated Router Config Telemetry & Remediation API (`:8080`) |
| `WAN-Untrusted` | `FRR - LabForge` | `eth0: 10.81.30.10/24` | Untrusted WAN host dropped cold at L3 by `Mgmt-FRR-FW` |

## Prerequisites
- GNS3 2.2.x server (`GNS3_SERVER`, defaulting to `http://127.0.0.1:3080`)
- GNS3 templates: `FRR - LabForge`, `Ethernet switch`, and `NAT` (temporary OOB package provisioning only)
- Python 3.10+ on the host to run `scripts/build_gns3_lab.py`, `scripts/setup_lab.py`, and `scripts/verify.py`

## Replication Paths
### Option A — Import Portable GNS3 Project
1. In GNS3, click **File → Import portable project** and select `gns3/conftest-opa-rego-network-policy-gate.gns3project`.
2. Start all nodes and run `python3 scripts/setup_lab.py`.

### Option B — Build from Scratch via GNS3 REST API
```bash
export GNS3_SERVER="http://127.0.0.1:3080"
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py
```

## Verification & Expected Output
Running `python3 scripts/verify.py` executes 6 live checks and archives `captures/verify-output.txt`, `captures/conftest-phase1-fail.json`, `captures/conftest-phase2-pass.json`, and `captures/conftest-config-audit.pcap`:
1. `T1_MGMT_FW_BLOCKS_WAN_AGENT`: `Mgmt-FRR-FW` drops `WAN-Untrusted` TCP/8080 cold.
2. `T2_UNAUTHENTICATED_AGENT_REJECTED_401`: Missing Bearer token returns `HTTP 401`.
3. `T3_CONFTEST_CATCHES_4_REGO_VIOLATIONS`: Phase 1 Conftest Rego v1 audit flags all 4 violations (Telnet, SSH PasswordAuth, `0.0.0.0/0` SSH, missing BGP TTL-security).
4. `T4_HARDENED_REMEDIATION_PASSES_ZERO_VIOLATIONS`: Phase 2 remediation passes Conftest with 0 violations (`rc=0`).
5. `T5_CONFTEST_BUNDLE_AND_PARSER_HEALTHY`: Conftest JSON parser & OPA 1.21.1 engine verified healthy.
6. `T6_WIRE_PCAP_CONFIG_AUDIT_ZERO_WAN`: `Mgmt-FRR-FW` `eth1` PCAP confirms live TCP/8080 audit traffic with 0 WAN packets.

## Cleanup
Stop all nodes and close `ag-demo-conftest-opa-rego-network-policy-gate` in GNS3 when finished.
