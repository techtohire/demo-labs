# Google Capirca Multi-Vendor Declarative Firewall Policy-as-Code Pipeline Lab

- **Upstream Repository:** [google/capirca](https://github.com/google/capirca) (861★ at discovery, actively maintained — latest release `v2.0.8`)
- **Category:** Network Automation
- **GNS3 Project:** `ag-demo-capirca-multivendor-firewall-policy-pipeline`

## Overview & Learning Objectives
Hand-editing vendor-specific ACLs on Cisco routers and Linux firewalls inevitably introduces drift, shadow rules, and copy-paste outages. In this 4-node, 3-zone air-gapped GNS3 lab, you deploy **Google Capirca** on `Policy-Compiler` to compile declarative `NETWORK.net`, `SERVICES.svc`, and `.pol` intent files simultaneously into **Cisco IOS extended ACLs** AND **Linux `iptables` policies**, push the compiled `iptables` rules over pinned Ed25519 SSHv2 (`RejectPolicy`) to `Edge-FRR-FW`, prove Phase 1 enforces `:443` while blocking `:8443`, `:5432`, and ALL `WAN-Untrusted` probes, and then add `allow-corp-telemetry` (`:8443`) declaratively in Phase 2 to verify zero-manual-CLI firewall automation end-to-end!

## Topology Diagram
![Google Capirca Multi-Vendor Firewall Policy Pipeline Topology](gns3/topology.png)

| Node | Template | Interfaces & IPs | Role |
|---|---|---|---|
| `Policy-Compiler` | `FRR - LabForge` | `eth0: 10.80.10.10/24` | Google Capirca compiler (Cisco IOS + Linux `iptables`) & pinned SSHv2 deployer |
| `Edge-FRR-FW` | `FRR - LabForge` | `eth0: .10.1`, `eth1: 172.16.80.1`, `eth2: .30.1` | 3-zone enforced firewall applying live Capirca-compiled `iptables-nft` rules |
| `DMZ-Services` | `FRR - LabForge` | `eth0: 172.16.80.10/24` | Segmented DMZ host serving `:443` (HTTPS API), `:8443` (Telemetry) & `:5432` (DB) |
| `WAN-Untrusted` | `FRR - LabForge` | `eth0: 10.80.30.10/24` | Untrusted external zone dropped cold across all DMZ ports & `:22` |

## Prerequisites
- GNS3 2.2.x server (`GNS3_SERVER`, defaulting to `http://127.0.0.1:3080`)
- GNS3 templates: `FRR - LabForge`, `Ethernet switch`, and `NAT` (temporary OOB package provisioning only)
- Python 3.10+ on the host to run `scripts/build_gns3_lab.py`, `scripts/setup_lab.py`, and `scripts/verify.py`

## Replication Paths
### Option A — Import Portable GNS3 Project
1. In GNS3, click **File → Import portable project** and select `gns3/capirca-multivendor-firewall-policy-pipeline.gns3project`.
2. Start all nodes and run `python3 scripts/setup_lab.py`.

### Option B — Build from Scratch via GNS3 REST API
```bash
export GNS3_SERVER="http://127.0.0.1:3080"
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py
```

## Verification & Expected Output
Running `python3 scripts/verify.py` executes 6 live checks and archives `captures/verify-output.txt`, `captures/edge_dmz_phase1.acl`, `captures/edge_dmz_phase1.ipt`, `captures/edge_dmz_phase2.acl`, `captures/edge_dmz_phase2.ipt`, and `captures/capirca-policy-deploy.pcap`:
1. `T1_CAPIRCA_MULTIVENDOR_IOS_AND_IPTABLES_COMPILE`: Capirca compiles `edge_dmz_phase1.pol` to BOTH valid Cisco IOS extended ACL and Linux `iptables` rules.
2. `T2_PHASE1_DEPLOYED_OVER_PINNED_SSH`: Compiled Phase 1 rules deployed & activated live on `Edge-FRR-FW` over pinned Ed25519 SSHv2.
3. `T3_PHASE1_LIVE_FIREWALL_ENFORCEMENT`: Corp `:443` allowed (`200 OK`); Corp `:8443` & `:5432` dropped; WAN `:443` & `:5432` dropped.
4. `T4_PHASE2_DECLARATIVE_8443_OPENED_DB_STILL_BLOCKED`: Phase 2 declarative policy opens `:8443` (`telemetry-api`) cleanly while keeping `:5432` and WAN blocked.
5. `T5_REJECTPOLICY_AND_WAN_SSH_BLOCKED`: Unpinned SSH host key rejected (`RejectPolicy`) and WAN `:22` blocked.
6. `T6_WIRE_PCAP_ENCRYPTED_SSH_AND_DMZ_FLOWS`: Wire PCAP proves encrypted SSHv2 deployment (`ssh_cleartext_leak=False`) + live DMZ flows.

## Cleanup
Stop all nodes and close `ag-demo-capirca-multivendor-firewall-policy-pipeline` in GNS3 when finished.
