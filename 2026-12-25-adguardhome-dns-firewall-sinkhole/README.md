# AdGuard Home v1.0.3 Enterprise DNS Firewall, C2 Sinkhole & Anti-Bypass Lab in GNS3

- **Featured Open-Source Project:** [AdguardTeam/AdGuardHome](https://github.com/AdguardTeam/AdGuardHome) (**39,560★** on GitHub at discovery, actively maintained Go DNS firewall & sinkhole, v1.0.3)
- **Category:** Network Security
- **Date:** 2026-12-25
- **GNS3 Project Name:** `ag-demo-adguardhome-dns-firewall-sinkhole`

## Overview & Learning Objectives

DNS is the #1 command-and-control (C2), phishing, and data-exfiltration channel used by modern malware — yet simply pointing endpoints to a DNS firewall fails the moment malware hardcodes `8.8.8.8` or an attacker-controlled resolver to bypass filtering!

In this hands-on multi-vendor GNS3 lab, you combine **AdGuard Home v1.0.3** with an **OSPF Area 0** enterprise perimeter (`Edge-FRR` + **Cisco IOSv 15.9.3-M12 QEMU** `WAN-IOSv`) and a live **anti-bypass `nftables` DNS guard**:
- Forward legitimate external DNS (`safe.partner.example` → `198.51.100.80`, `docs.vendor.example` → `198.51.100.81`) cleanly across OSPF Area 0 to `Upstream-DNS`, while serving split-horizon internal rewrites (`erp.corp.internal` → `172.16.130.50`).
- Enforce **AdGuard Home Threat-Intel C2 Sinkhole Rules** (`||evil-c2.example^`, `||ransomware.example^`, `||cryptominer.example^`, `||phish-login.example^`) returning `0.0.0.0` locally — proving **zero malicious C2 queries** ever leave the enterprise to `Upstream-DNS`.
- Enforce **perimeter anti-bypass `nftables` rules** on `Edge-FRR` permitting ONLY `AdGuard-DNS` (`10.130.20.53`) to send UDP/53 or TCP/53 externally while dropping and counting rogue `Corp-Client` direct UDP/53, TCP/53, and DoT TCP/853 bypass attempts.
- Inspect real-time security telemetry via AdGuard Home's REST API (`/control/status`, `/control/stats`, `/control/querylog`) and wire-level PCAP forensics (`captures/adguard-dns-firewall.pcap`).

## Lab Topology

![AdGuard Home DNS Firewall Topology](gns3/topology.png)

### Node, Interface & IP Table

| Node | GNS3 Template | Interfaces & IPs | Role |
|---|---|---|---|
| `Corp-Client` | `FRR - LabForge` | `eth0`: `172.16.130.10/24` (gw `.130.1`, DNS `10.130.20.53`) | Corporate workstation running clean queries, C2 lookups, and rogue direct UDP/53 bypass attempts |
| `AdGuard-DNS` | `FRR - LabForge` | `eth0`: `10.130.20.53/24` (gw `.20.1`); `eth1` OOB-NAT (DOWN post-install) | **AdGuard Home v1.0.3** DNS Firewall (`:53`), Threat-Intel C2 Sinkhole, Rewrites & REST API (`:3000`) |
| `Edge-FRR` | `FRR - LabForge` | `lo`: `10.130.0.1/32`, `eth0`: `10.130.12.1/30`, `eth1`: `172.16.130.1/24`, `eth2`: `10.130.20.1/24` | OSPF Area 0 perimeter router + `nftables` anti-bypass `dns_guard` firewall |
| `WAN-IOSv` | `Cisco IOSv 15.9.3-M12 (CML)` | `Lo0`: `10.130.0.2/32`, `Gi0/0`: `10.130.12.2/30`, `Gi0/1`: `198.51.100.1/24` | Cross-vendor Cisco IOSv QEMU WAN router peering OSPF Area 0 with `Edge-FRR` |
| `Upstream-DNS` | `FRR - LabForge` | `eth0`: `198.51.100.53/24` (gw `.100.1`) | Authoritative RFC 1035 UDP/53 upstream resolver logging all external queries |

## Replication Paths

### Option A: Import the Portable GNS3 Project
1. In GNS3, select **File → Import portable project** and open `gns3/adguardhome-dns-firewall-sinkhole.gns3project`.
2. Start all nodes and run `python3 scripts/deploy_lab.py`.

### Option B: Build from Scratch via REST API
```bash
export GNS3_SERVER=http://127.0.0.1:3080
python3 scripts/build_gns3_lab.py
python3 scripts/deploy_lab.py
python3 scripts/verify.py
```

## Verification Checks (`scripts/verify.py`)

1. **OSPF Area 0 Convergence & OOB Isolation:** `Edge-FRR` ↔ `WAN-IOSv` FULL adjacency; `198.51.100.0/24` learned; OOB `eth1`/`eth3` DOWN.
2. **AdGuard Home Running & Protection Active:** `/control/status` returns `running: true` and `protection_enabled: true`.
3. **Legitimate Forwarding & Split-Horizon Rewrites:** `safe.partner.example` → `198.51.100.80`, `docs.vendor.example` → `198.51.100.81`, `erp.corp.internal` → `172.16.130.50`, `siem.soc.internal` → `10.130.20.100`.
4. **Threat-Intel C2 Sinkhole Enforcement:** All 4 C2/ransomware/cryptominer/phishing domains return `0.0.0.0`, and `0` C2 queries reach `Upstream-DNS`.
5. **Anti-Bypass `nftables` DNS Guard:** Direct `Corp-Client` → `198.51.100.53:53` queries time out cleanly while `Edge-FRR` `drop-rogue-udp53` packet counter increments live.
6. **AdGuard Home Telemetry API & PCAP Evidence:** `/control/stats`, `/control/querylog`, and `captures/adguard-dns-firewall.pcap` confirm exact query/block counts and wire evidence.

## Cleanup

Stop all nodes and close the GNS3 project (`ag-demo-adguardhome-dns-firewall-sinkhole`) when finished to reclaim host RAM and CPU.
