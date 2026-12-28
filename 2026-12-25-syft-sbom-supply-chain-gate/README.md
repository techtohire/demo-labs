# Anchore Syft v1.58.0 Multi-Zone DevSecOps SBOM Supply-Chain Gate Lab

- **Upstream Repository:** [anchore/syft](https://github.com/anchore/syft) (10,129★ at discovery, actively maintained — latest release `v1.58.0`)
- **Category:** Open-Source Security Tools
- **GNS3 Project:** `ag-demo-syft-sbom-supply-chain-gate`

## Overview & Learning Objectives
Modern DevSecOps pipelines must generate machine-readable Software Bills of Materials (**SBOMs**) and enforce automated admission gates before artifacts ever reach production. In this 3-zone segmented GNS3 lab, you deploy **Anchore Syft `v1.58.0`** on an isolated CI/CD runner (`Build-Runner`) to generate both **CycloneDX 1.7** and **SPDX 2.3** SBOMs, transmit CycloneDX payloads across a default-deny `iptables-nft` perimeter firewall (`Edge-FRR-FW`) to an authenticated `Release-Gate-Hub (:8080)`, prove that vulnerable legacy `PyYAML==3.13` builds are blocked with `HTTP 403`, and verify that hardened `PyYAML==6.0.2` builds pass with `HTTP 200` and a SHA-256 attestation digest — while `WAN-Untrusted` probes are dropped cold at Layer 3.

## Topology Diagram
![Anchore Syft SBOM Supply-Chain Gate Topology](gns3/topology.png)

| Node | Template | Interfaces & IPs | Role |
|---|---|---|---|
| `Build-Runner` | `FRR - LabForge` | `eth0: 10.77.10.10/24` | Anchore Syft `v1.58.0` dual SBOM generator (`CycloneDX 1.7` + `SPDX 2.3`) |
| `Edge-FRR-FW` | `FRR - LabForge` | `eth0: 10.77.10.1/24`, `eth1: 172.16.77.1/24`, `eth2: 10.77.30.1/24` | 3-zone `iptables-nft` default `FORWARD DROP` firewall & wire PCAP sensor |
| `Release-Gate-Hub` | `FRR - LabForge` | `eth0: 172.16.77.10/24` | Authenticated CycloneDX SBOM Policy Gate (`:8080`) + JSONL Audit Ledger |
| `WAN-Untrusted` | `FRR - LabForge` | `eth0: 10.77.30.10/24` | Untrusted external zone blocked cold at L3 from `:8080` |

## Prerequisites
- GNS3 2.2.x server (`GNS3_SERVER`, defaulting to `http://127.0.0.1:3080`)
- GNS3 template: `FRR - LabForge` (Docker) and `NAT` (temporary OOB package provisioning only)
- Python 3.10+ on the host to run `scripts/build_gns3_lab.py`, `scripts/setup_lab.py`, and `scripts/verify.py`

## Replication Paths
### Option A — Import Portable GNS3 Project
1. In GNS3, click **File → Import portable project** and select `gns3/syft-sbom-supply-chain-gate.gns3project`.
2. Start all nodes and run `python3 scripts/setup_lab.py`.

### Option B — Build from Scratch via GNS3 REST API
```bash
export GNS3_SERVER="http://127.0.0.1:3080"
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py
```

## Verification & Expected Output
Running `python3 scripts/verify.py` executes 6 live end-to-end checks and saves `captures/verify-output.txt`, `captures/release-v1-cyclonedx.json`, `captures/release-v1-spdx.json`, `captures/release-v2-cyclonedx.json`, `captures/sbom-gate-ledger.json`, and `captures/syft-sbom-gate.pcap`:
1. `T1_EDGE_FW_BLOCKS_WAN_GATE`: `WAN-Untrusted` TCP/8080 probe dropped at `Edge-FRR-FW`.
2. `T2_SYFT_DUAL_SBOM_GENERATION`: Syft `v1.58.0` generates valid CycloneDX 1.7 & SPDX 2.3 JSON SBOMs (`>=4` packages including `PyYAML==3.13`).
3. `T3_GATE_REJECTS_UNAUTH_AND_V1_PYYAML`: Unauthenticated POST returns `HTTP 401`; non-compliant `release-v1-uncompliant` SBOM returns `HTTP 403 DENIED`.
4. `T4_HARDENED_V2_APPROVED_200`: Hardened `release-v2-hardened` (`PyYAML==6.0.2`) SBOM approved with `HTTP 200 APPROVED` and 64-hex SHA-256 receipt.
5. `T5_AUDIT_LEDGER_ZERO_WAN_FORGERY`: Audit ledger records exact 1 `DENIED`, 1 `APPROVED`, and 0 forged WAN submissions.
6. `T6_WIRE_PCAP_SBOM_EXCHANGE`: `Edge-FRR-FW` `eth1` PCAP confirms live CycloneDX TCP/8080 exchange with zero `10.77.30.10` wire leakage.

## Cleanup
Stop all nodes and close `ag-demo-syft-sbom-supply-chain-gate` in GNS3 when finished.
