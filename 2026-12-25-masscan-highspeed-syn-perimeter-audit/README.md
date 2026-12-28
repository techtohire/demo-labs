# Masscan High-Speed Stateless SYN Perimeter Audit & Firewall Hardening Lab

- **Featured Open-Source Project:** [robertdavidgraham/masscan](https://github.com/robertdavidgraham/masscan) (**26,238 stars**)
- **Category:** Open-Source Security Tools
- **Lab Architecture:** 4-node, 3-zone air-gapped GNS3 topology (`Recon-Masscan` → `Edge-FRR-FW` → `DMZ-Fleet` & `Internal-Vault`)

## Overview & Learning Objectives

[Masscan](https://github.com/robertdavidgraham/masscan) is one of the highest-star open-source security tools on GitHub (26,238+ stars), engineered around an asynchronous, stateless custom user-space TCP/IP stack capable of transmitting SYN probes at massive packet rates without maintaining per-connection OS kernel state. Security engineering and SecOps teams routinely use Masscan in continuous external attack-surface management (EASM) pipelines to audit perimeter firewalls for accidental rule drift—catching newly exposed management ports like Docker daemons (`:2375`), admin portals (`:8080`), or Elasticsearch (`:9200`) in seconds.

In this hands-on GNS3 lab you will:
1. Build a realistic 3-zone segmented enterprise perimeter (`WAN-Recon`, `DMZ-Services`, and `Internal-Vault`) enforced by `iptables-nft` on an FRR perimeter firewall (`Edge-FRR-FW`).
2. Prove air-gapped isolation and confirm that Masscan's stateless SYN sweep against `Internal-Vault` (`10.52.20.10:8200`) returns zero open ports while incrementing `Edge-FRR-FW` `DROP` counters.
3. Run a Phase-1 Masscan audit (`--rate 1000 -oJ`) across a misconfigured permissive DMZ rule and catch all 5 exposed TCP services (`80`, `443`, `2375`, `8080`, `9200`) in structured JSON.
4. Harden `Edge-FRR-FW` to permit strictly TCP `80` and `443`, re-run Masscan to verify attack-surface reduction (`5 → 2`), validate application continuity (`HTTP 200` on `:80`, `BLOCKED` on `:2375`), and inspect wire-level stateless `SYN` / `SYN-ACK` / `RST` frames in `captures/masscan-audit.pcap`.

## Topology Diagram

![Masscan High-Speed Stateless SYN Perimeter Audit Topology](gns3/topology.png)

## IP, Interface & Zone Table

| Node | Template | Interface | IP / Subnet | Zone / Role |
|---|---|---|---|---|
| `Recon-Masscan` | `Alpine Linux` | `eth0` | `10.52.30.10/24` (gw `10.52.30.1`) | WAN-Recon (Masscan stateless SYN scanner + `curl`) |
| `Recon-Masscan` | `Alpine Linux` | `eth1` | `DOWN` (air-gapped) | Temporary OOB provisioning |
| `Edge-FRR-FW` | `FRR - LabForge` | `eth0` | `10.52.30.1/24` | WAN-facing perimeter interface |
| `Edge-FRR-FW` | `FRR - LabForge` | `eth1` | `172.16.52.1/24` | DMZ interface (`tcpdump` wire capture point) |
| `Edge-FRR-FW` | `FRR - LabForge` | `eth2` | `10.52.20.1/24` | Internal Vault gateway (`WAN -> Vault` ALWAYS `DROP`) |
| `Edge-FRR-FW` | `FRR - LabForge` | `eth3` | `DOWN` (air-gapped) | Temporary OOB provisioning |
| `DMZ-Fleet` | `Alpine Linux` | `eth0` | `172.16.52.10/24` (gw `172.16.52.1`) | 5-port target (`:80`, `:443`, `:2375`, `:8080`, `:9200`) |
| `Internal-Vault` | `Alpine Linux` | `eth0` | `10.52.20.10/24` (gw `10.52.20.1`) | Segmented internal secrets service (`:8200`) |

## Prerequisites

- **GNS3 Server:** 2.2.x (default `GNS3_SERVER=http://127.0.0.1:3080`)
- **GNS3 Templates:** `Alpine Linux`, `FRR - LabForge`, `NAT`, `Ethernet switch`
- **Host Tools:** Python 3.10+, Docker Engine (for GNS3 Docker node execution)
- **Container Packages (auto-installed during temporary OOB bootstrap, then air-gapped):** `masscan`, `curl`, `iptables`, `tcpdump`, `python3`

## Replication Paths

### Option A — Import Portable GNS3 Project
1. In GNS3, open **File → Import portable project** and select `gns3/masscan-highspeed-syn-perimeter-audit.gns3project`.
2. Run setup and verification:
   ```bash
   python3 scripts/setup_lab.py
   python3 scripts/verify.py
   ```

### Option B — Build From Scratch via GNS3 REST API
```bash
export GNS3_SERVER="http://127.0.0.1:3080"
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py
```

## Step-by-Step Demo Commands & Expected Output

1. **Bootstrap & Air-Gap the Topology:**
   ```bash
   python3 scripts/setup_lab.py
   ```
   Installs `masscan`, `curl`, `iptables`, `tcpdump`, and `python3` via temporary OOB NAT links, then flushes and shuts down all OOB interfaces (`eth1`/`eth3` `DOWN`), starts the 5-port `configs/dmz_multiport.py` service fleet on `DMZ-Fleet`, starts the `:8200` listener on `Internal-Vault`, and loads the Phase-1 permissive DMZ rule on `Edge-FRR-FW`.

2. **Phase-1 Stateless SYN Sweep (Inside `Recon-Masscan`):**
   ```bash
   masscan 172.16.52.10 -p80,443,2375,8080,9200 --rate 1000 --wait 2 -e eth0 -oJ /tmp/p1.json
   cat /tmp/p1.json
   ```
   Expected result: JSON records all 5 open ports (`80`, `443`, `2375`, `8080`, `9200`) on `172.16.52.10`—immediately catching unauthenticated Docker API `:2375`, Admin `:8080`, and Elasticsearch `:9200`.

3. **Phase-2 Perimeter Hardening & Re-Audit:**
   ```bash
   python3 scripts/verify.py | tee captures/verify-output.txt
   ```
   Expected result: **`RESULT: 6/6 CHECKS PASSED`** proving Vault isolation (`0` open), Phase-1 5-port detection, structured JSON attribution, Phase-2 reduction (`[80, 443]` only), public `:80` `HTTP 200` continuity with `:2375` `BLOCKED`, and wire-level PCAP capture (`captures/masscan-audit.pcap`).

## Artifacts & Captures
- `configs/dmz_multiport.py` — 5-port DMZ multi-service listener (`:80`, `:443`, `:2375`, `:8080`, `:9200`)
- `captures/verify-output.txt` — Full 6/6 passing verification transcript
- `captures/masscan-phase1-exposed.json` & `captures/masscan-phase2-hardened.json` — Raw Masscan JSON before & after firewall remediation
- `captures/masscan-summary.json` — Structured verification summary
- `captures/masscan-audit.pcap` & `captures/pcap-summary.txt` — Wire-level capture from `Edge-FRR-FW eth1` showing stateless `SYN`, `SYN-ACK`, and `RST` packets

## Troubleshooting & Cleanup

- **Masscan reports 0 ports on Phase 1:** Ensure ARP is primed between `Recon-Masscan` (`10.52.30.10`) and `Edge-FRR-FW` (`10.52.30.1`) via `ping -c 1 10.52.30.1` so Masscan's raw Ethernet frame builder resolves the gateway MAC immediately.
- **Cleanup:** Stop all nodes and close the GNS3 project when finished to reclaim CPU and RAM.
