# Keepalived VRRP HA Gateway Failover, Health Tracking & Preemption Lab (GNS3)

- **Category:** Network Automation
- **Upstream GitHub Project:** [acassen/keepalived](https://github.com/acassen/keepalived) (**4,771★** at discovery, actively maintained in C)
- **GNS3 Project Name:** `ag-demo-keepalived-vrrp-ha-gateway-failover`
- **Verification Status:** Automated 6/6 live air-gapped verification (`captures/verify-output.txt`)

## Overview & Learning Objectives

[Keepalived](https://github.com/acassen/keepalived) is the industry-standard Linux Virtual Router Redundancy Protocol (VRRP) and LVS high-availability daemon powering production gateways, load balancers, and Kubernetes control planes worldwide.

In this hands-on air-gapped GNS3 lab, you will build and verify a complete **active/standby redundant gateway architecture** with **zero client-side route modifications**:
1. Elect a deterministic VRRP v2 **MASTER** (`GW-Primary`, priority `150`) and **BACKUP** (`GW-Backup`, priority `120`) sharing Floating Virtual IP **`10.38.10.1/24`** (VRID `38`, multicast `224.0.0.18`, IP protocol `112`).
2. Prove baseline forwarding through the floating VIP via SNAT identity attribution on `Upstream-App` (`172.16.38.10:8080/whoami` returning `172.16.38.2` = `GW-Primary`) and matching `LAN-Host` ARP cache MAC verification.
3. Trigger an automated **`vrrp_script` (`chk_uplink`)** failure on `GW-Primary`, dropping its effective priority (`150 - 60 = 90 < 120`) so `GW-Backup` promotes to **MASTER**, binds `10.38.10.1/24`, and broadcasts **3× Gratuitous ARP** frames.
4. Prove zero-touch client failover: `LAN-Host` keeps its exact `default via 10.38.10.1` route, dynamically updates its ARP table to `GW-Backup`'s MAC, and receives `200 OK` forwarded through `172.16.38.3` (`GW-Backup`).
5. Restore `GW-Primary` health and verify **automatic preemption** (`preempt_delay 1`) seamlessly reclaiming `MASTER` and shifting traffic back to `172.16.38.2`.
6. Inspect the real wire capture (`captures/vrrp-failover.pcap`) showing VRRPv2 advertisements (priorities `150`, `90`, `120`) and Gratuitous ARP frames.

## Network Topology

![Keepalived VRRP HA Gateway Failover Topology](gns3/topology.png)

### IP, Interface & VRRP Plan

| Node | Template | Interface | IP / Role | Notes |
| --- | --- | --- | --- | --- |
| `LAN-Host` | `FRR - LabForge` | `eth0` | `10.38.10.10/24` | Default GW **`10.38.10.1`** (Floating VIP); `eth1` OOB disabled during tests |
| `LAN-Switch` | `Ethernet switch` | `port0..2` | L2 Access Domain | Carries `10.38.10.0/24`, VRRP `224.0.0.18`, and Gratuitous ARP |
| `GW-Primary` | `FRR - LabForge` | `eth0` / `eth1` | `10.38.10.2/24` (+ VIP `10.38.10.1/24`) / `172.16.38.2/24` | VRRP `MASTER` (VRID 38, prio `150`, `chk_uplink` weight `-60`), SNAT `.2` |
| `GW-Backup` | `FRR - LabForge` | `eth0` / `eth1` | `10.38.10.3/24` (+ Standby VIP) / `172.16.38.3/24` | VRRP `BACKUP` (VRID 38, prio `120`), SNAT `.3`, `tcpdump` PCAP sensor |
| `WAN-Switch` | `Ethernet switch` | `port0..2` | L2 Upstream WAN | Connects both gateways to `Upstream-App` (`172.16.38.0/24`) |
| `Upstream-App` | `FRR - LabForge` | `eth0` | `172.16.38.10/24` | Python3 HTTP `:8080/whoami` returning active SNAT gateway JSON |

## Prerequisites

- Local GNS3 server (`2.2.x`) reachable at `GNS3_SERVER` (defaults to `http://127.0.0.1:3080`)
- GNS3 templates: `FRR - LabForge` (`frrouting/frr:latest`), `Ethernet switch`, `NAT`
- Host tools: `python3`, `docker` CLI access for container provisioning and verification
- In-lab packages (installed automatically during temporary OOB phase, then air-gapped): `keepalived`, `tcpdump`, `curl`, `iptables`, `iproute2`, `python3`

## Replication Paths

### Option A — Import Portable GNS3 Project
1. In GNS3 GUI: **File -> Import portable project** -> select `gns3/keepalived-vrrp-ha-gateway-failover.gns3project`.
2. Start all nodes and run:
   ```bash
   python3 scripts/setup_lab.py
   python3 scripts/verify.py
   ```

### Option B — Build from Scratch via GNS3 REST API
```bash
export GNS3_SERVER=http://127.0.0.1:3080
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py
```

## Step-by-Step Verification & Manual Exploration

Run the automated 6-check test suite:
```bash
python3 scripts/verify.py
```

Key manual commands inside the containers:
- Check VIP ownership on `GW-Primary` / `GW-Backup`:
  ```sh
  ip -4 addr show dev eth0
  cat /var/log/vrrp-state.log
  ```
- Verify active gateway identity & ARP binding from `LAN-Host`:
  ```sh
  curl -s http://172.16.38.10:8080/whoami
  ip neigh show 10.38.10.1 dev eth0
  ```
- Simulate tracked uplink fault and recovery on `GW-Primary`:
  ```sh
  rm -f /tmp/gw_healthy   # Priority 150 -> 90 (< 120), GW-Backup takes VIP
  touch /tmp/gw_healthy   # Priority 90 -> 150 (> 120), GW-Primary preempts
  ```
- Inspect captured VRRP + Gratuitous ARP packets:
  ```sh
  tcpdump -nn -r captures/vrrp-failover.pcap
  ```

## Artifacts Included

- `gns3/keepalived-vrrp-ha-gateway-failover.gns3project` — Portable GNS3 archive
- `gns3/topology.json`, `gns3/topology.svg`, `gns3/topology.png` — Topology metadata & diagram
- `configs/keepalived-primary.conf`, `configs/keepalived-backup.conf` — Production VRRP configs
- `configs/chk_uplink.sh`, `configs/vrrp_notify.sh`, `configs/upstream_app.py` — Health track, notify hook & echo API
- `scripts/build_gns3_lab.py`, `scripts/setup_lab.py`, `scripts/verify.py` — Full automation suite
- `captures/verify-output.txt`, `captures/vrrp-failover.pcap`, `captures/vrrp-state-primary.log`, `captures/vrrp-state-backup.log`, `captures/pcap-summary.txt`, `captures/keepalived-summary.json` — Real verification proof

## Troubleshooting & Cleanup

- **VRRP multicast blocked after OOB shutdown:** Ensure `ip route replace 224.0.0.0/4 dev eth0` is present on both gateways (`scripts/setup_lab.py` applies this automatically).
- **Script security warnings:** Keep `/usr/local/bin/chk_uplink.sh` and `/usr/local/bin/vrrp_notify.sh` owned by `root` with mode `0755`.
- **Cleanup:** Stop all nodes and close `ag-demo-keepalived-vrrp-ha-gateway-failover` in GNS3 when finished.
