# Recording Walkthrough: Keepalived VRRP HA Gateway Failover & Preemption (GNS3)

## Intro Reminder (Viewer CTA)
- Welcome viewers to this live hands-on GNS3 Network Automation masterclass featuring **[acassen/keepalived](https://github.com/acassen/keepalived)** (4,771 GitHub stars).
- Before diving into the topology, remind viewers to check out our in-depth networking and cloud security courses on Udemy at **https://www.udemy.com/user/ccai/** and explore hands-on engineering guides and career resources at **https://www.techtohire.com/about**.

## Segment 1 — Architecture & Floating VIP Design
- Highlight `gns3/topology.png`: point out `LAN-Host` (`10.38.10.10/24`) configured with a single unchanging default gateway **`10.38.10.1`** — the VRRP Floating VIP.
- Explain why single-gateway designs create a hard single point of failure and how VRRP v2 (IP protocol 112, multicast `224.0.0.18`, VRID `38`) coordinates `GW-Primary` (`10.38.10.2`, priority `150`) and `GW-Backup` (`10.38.10.3`, priority `120`).
- Highlight the deterministic attribution trick: `GW-Primary` SNATs outbound LAN traffic to `172.16.38.2` while `GW-Backup` SNATs to `172.16.38.3`, so `Upstream-App` (`:8080/whoami`) proves in real time which gateway carried every single HTTP request.

## Segment 2 — Production Config Deep Dive
- Walk through `configs/keepalived-primary.conf`: `enable_script_security`, `vrrp_garp_master_repeat 3`, `vrrp_script chk_uplink` (`interval 1`, `fall 2`, `rise 2`, `weight -60`), `virtual_ipaddress { 10.38.10.1/24 }`, and `notify /usr/local/bin/vrrp_notify.sh`.
- Contrast with `configs/keepalived-backup.conf` (`state BACKUP`, `priority 120`, matching `virtual_router_id 38` and `auth_pass vrrp38ha`).
- Highlight why `224.0.0.0/4 dev eth0` is critical on air-gapped gateways with no OOB default route.

## Segment 3 — Live Build, Air-Gap & Baseline Proof
- Run `python3 scripts/build_gns3_lab.py` and `python3 scripts/setup_lab.py`.
- Point out OOB interfaces (`eth1`/`eth2`) are shut DOWN before verification starts.
- Show `GW-Primary` holding `10.38.10.1/24` and `LAN-Host` querying `http://172.16.38.10:8080/whoami` -> `active_gateway: "GW-Primary"`, `client_ip: "172.16.38.2"`, and `ip neigh show 10.38.10.1` matching `GW-Primary`'s MAC address.

## Segment 4 — Triggering Live Track-Script Failover & GARP Shift
- Run `python3 scripts/verify.py` (or interactively `rm -f /tmp/gw_healthy` on `GW-Primary`).
- Watch `chk_uplink.sh` fail twice (`fall 2`), reducing `GW-Primary` priority `150 -> 90` (`< 120`).
- Show `GW-Backup` promoting to `MASTER`, logging `state=MASTER` via `vrrp_notify.sh`, binding `10.38.10.1/24`, and sending 3× Gratuitous ARP frames.
- Highlight `LAN-Host` immediately reaching `Upstream-App` via `172.16.38.3` (`GW-Backup`) with its ARP table automatically updated to `GW-Backup`'s MAC — zero client changes!

## Segment 5 — Automated Preemption & Wire PCAP Forensics
- Restore `/tmp/gw_healthy` on `GW-Primary` -> `rise 2` restores priority `150 > 120` -> `GW-Primary` preempts back to `MASTER` and traffic returns to `172.16.38.2`.
- Open `captures/pcap-summary.txt` / `captures/vrrp-failover.pcap` in `tcpdump` to highlight real IP proto 112 `VRRPv2` packets transitioning `prio 150 -> prio 90 -> prio 120 -> prio 150` alongside Gratuitous ARP announcements.

## Outro Reminder (Viewer CTA)
- Recap all 6 live verification checks (`6/6 PASS`) and point viewers to the portable `.gns3project`, scripts, and configs to replicate the lab locally.
- Remind viewers one more time to explore full hands-on networking, cloud, and security courses on Udemy at **https://www.udemy.com/user/ccai/** and visit **https://www.techtohire.com/about** for more engineering resources.
