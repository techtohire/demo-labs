# Nmap SYN, Service-Version (-sV) & NSE Perimeter Firewall Audit Lab (GNS3 Demo #47)

Build and audit a 100% air-gapped 3-zone perimeter security lab in GNS3 using **[nmap/nmap](https://github.com/nmap/nmap)** (14,373★ on GitHub).

## Learning Objectives
- Verify perimeter firewall segmentation by running stealth TCP SYN (`-sS`) scans against `Internal-Core` (`10.47.20.10:5432`) and confirming `filtered` status alongside `Edge-FRR-FW` DROP counters.
- Run **Phase 1 Nmap `-sS -sV --script http-title,banner -oX`** against an over-permissive DMZ firewall rule, exposing all 4 ports (`2222/ssh`, `6379/redis`, `8080/http`, `9000/admin`) plus live service banners and HTML titles.
- Apply **Phase 2 least-privilege firewall hardening** restricting WAN -> DMZ strictly to `TCP/8080`, then re-run Nmap XML audits proving attack surface dropped `4 -> 1` (`[8080]` open; `[2222, 6379, 9000]` filtered).
- Capture real Nmap SYN, SYN-ACK, RST, and NSE service-probe packets on `Edge-FRR-FW eth1`.

## Topology & IP Plan

![Topology](gns3/topology.png)

| Node | GNS3 Template | Interface / IP | Role |
|---|---|---|---|
| `Recon-Nmap` | `FRR - LabForge` | `eth0: 10.47.30.10/24` | External WAN security scanner running Nmap + NSE scripts |
| `Edge-FRR-FW` | `FRR - LabForge` | `eth0: .30.1`, `eth1: 172.16.47.1`, `eth2: 10.47.20.1` | Perimeter firewall transitioning Phase 1 broad -> Phase 2 `:8080` only + PCAP sensor |
| `DMZ-Services` | `FRR - LabForge` | `eth0: 172.16.47.10/24` | Multi-port server (`:8080` HTTP, `:2222` SSH banner, `:6379` Redis banner, `:9000` Admin API) |
| `Internal-Core` | `FRR - LabForge` | `eth0: 10.47.20.10/24` | Isolated DB tier (`:5432`) — always filtered from WAN |

## Two Replication Paths
- **Option A:** Import `gns3/nmap-syn-nse-perimeter-firewall-audit.gns3project` in GNS3, then run `python3 scripts/setup_lab.py && python3 scripts/verify.py`.
- **Option B:** Run `python3 scripts/build_gns3_lab.py && python3 scripts/setup_lab.py && python3 scripts/verify.py`.

## Cleanup
Stop all nodes and close project `ag-demo-nmap-syn-nse-perimeter-firewall-audit` in GNS3 when finished.
