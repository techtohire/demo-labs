# ProjectDiscovery naabu v2.8.0 — Routed Perimeter Firewall & Shadow-Port Exposure Audit (GNS3 Lab)

- **Upstream Repository:** [projectdiscovery/naabu](https://github.com/projectdiscovery/naabu) (`6,473★` at discovery, `v2.8.0` musl static binary)
- **Category:** Open-Source Security Tools
- **GNS3 Project:** `ag-demo-naabu-perimeter-port-exposure-audit`

## Overview & Learning Objectives
Misconfigured perimeter firewalls routinely leave debug admin ports (`:8080`), unauthenticated caches (`:6379`), and internal database ports (`:5432`, `:9200`) reachable across Layer 3 segments. In this live 3-zone routed GNS3 lab, you will:
1. Deploy `projectdiscovery/naabu v2.8.0` inside an air-gapped `Sec-Auditor` node (`10.31.30.10/24`).
2. Run a **Phase 1 baseline audit** across a permissive `Edge-FRR-FW` firewall (`iptables-nft`) and catch all **6/6** open TCP services across `DMZ-Web-App` (`172.16.31.10`) and `Internal-DB` (`10.31.20.10`).
3. Apply a **Phase 2 least-privilege `iptables-nft` policy** allowing ONLY `172.16.31.10:80,443` and DROPPING all shadow DMZ and internal DB ports.
4. Re-scan with `naabu -s c -json` to verify **100% elimination** of all 4 unauthorized ports (`6 -> 2` allowed ports), inspect live kernel `DROP` packet counters, and archive the wire PCAP + before/after JSON diff.

## Topology
![Topology](gns3/topology.png)

| Node | Template | Interfaces | Role |
|---|---|---|---|
| `Sec-Auditor` | `FRR - LabForge` | `eth0: 10.31.30.10/24`, `eth1: OOB-NAT (DOWN)` | `naabu v2.8.0` air-gapped scanner |
| `Edge-FRR-FW` | `FRR - LabForge` | `eth0: 10.31.30.1/24`, `eth1: 172.16.31.1/24`, `eth2: 10.31.20.1/24` | `iptables-nft` perimeter firewall |
| `DMZ-Web-App` | `FRR - LabForge` | `eth0: 172.16.31.10/24` | TCP `:80`, `:443`, `:8080`, `:6379` |
| `Internal-DB` | `FRR - LabForge` | `eth0: 10.31.20.10/24` | TCP `:5432`, `:9200` |
| `OOB-NAT` | `NAT` | `nat0` | Temporary download NAT (disabled before scan) |

## Two Replication Paths
- **Option A (Portable GNS3 Archive):** In GNS3, select `File -> Import portable project` and choose `gns3/naabu-perimeter-port-exposure-audit.gns3project`.
- **Option B (Automated REST API Build):**
```bash
export GNS3_SERVER=http://127.0.0.1:3080
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py
```

## Verification & Cleanup
Run `python3 scripts/verify.py` and confirm `SUMMARY: 6/6 CHECKS PASSED`. Outputs are written to `captures/verify-output.txt`, `captures/naabu-phase1-exposed.jsonl`, `captures/naabu-phase2-hardened.jsonl`, `captures/edge-fw-counters.txt`, `captures/naabu-exposure-diff.json`, and `captures/naabu-perimeter-audit.pcap`. When finished, stop all nodes and close the project in GNS3.
