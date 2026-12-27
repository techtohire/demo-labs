# AdGuard Home v1.0.3 Enterprise DNS Firewall, C2 Sinkhole & Anti-Bypass nftables Lab

Watch the demo: https://www.youtube.com/watch?v=tyselt4DrLA

## Overview

Comprehensive hands-on live Network Security masterclass in GNS3 powered by AdGuard Home (AdguardTeam/AdGuardHome — 39,560+ stars on GitHub)! Deploy AdGuard Home v1.0.3 inside a real 5-node cross-vendor OSPF Area 0 topology alongside Cisco IOSv 15.9.3-M12 QEMU (`WAN-IOSv`) and `Edge-FRR` enforcing an anti-bypass `nftables` DNS guard — proving 4/4 malicious C2 sinkholing to `0.0.0.0`, zero upstream C2 leakage, split-horizon internal rewrites, and live kernel drops on rogue direct UDP/53 bypass attempts!

What You Will Master & Replicate:
• 5-node cross-vendor OSPF Area 0 GNS3 topology: `Corp-Client` + `AdGuard-DNS` (v1.0.3) + `Edge-FRR` (nftables `dns_guard`) + `WAN-IOSv` (Cisco IOSv 15.9 QEMU) + `Upstream-DNS`
• Declarative `AdGuardHome.yaml` with threat-intel C2 rules (`||evil-c2.example^`, `||ransomware.example^`, `||cryptominer.example^`, `||phish-login.example^`) & split-horizon rewrites (`erp.corp.internal` → `172.16.130.50`)
• Live C2 sinkhole proof: 4/4 C2 domains return `0.0.0.0` locally & `upstream_c2_leaks=0` on `Upstream-DNS`!
• Perimeter Anti-Bypass `nftables` Guard (`edge-frr-nftables.conf`): permits ONLY `10.130.20.53` (`packets 2 bytes 131`) while dropping direct `Corp-Client` UDP/53, TCP/53 & DoT TCP/853 bypass attempts (`packets 2 bytes 134`)!
• Live AdGuard Home REST API telemetry (`/control/status`, `/control/stats`, `/control/querylog`), 4.9 KB wire PCAP (`adguard-dns-firewall.pcap`) & Anycast BGP HA scaling!

Upstream Open-Source Project:
• AdGuard Home on GitHub: https://github.com/AdguardTeam/AdGuardHome

Hands-On Courses & Resources:
• Udemy Classes: https://www.udemy.com/user/ccai/
• TechToHire Engineering Resources: https://www.techtohire.com/about

Chapters:
00:00 Intro: AdGuard Home Enterprise DNS Firewall & Anti-Bypass Masterclass
02:39 5-Node Cross-Vendor OSPF Area 0 Topology & Anti-Bypass Placement
04:48 Hop-by-Hop Walk #1: Clean External DNS Forwarding & Split-Horizon Rewrites
07:20 Hop-by-Hop Walk #2: C2 Threat-Intel Sinkhole & Anti-Bypass nftables Drop
09:40 Real QEMU Screen Capture & Solving the nftables File-Reload Gotcha
11:31 Deep Dive: AdGuardHome.yaml Threat-Intel Rules & Split-Horizon Rewrites
13:28 Deep Dive: Edge-FRR Anti-Bypass nftables Policy & Cross-Vendor OSPF Configs
15:16 Live Demo Part 1: Verifying OSPF FULL, OOB Isolation & AdGuard Home v1.0.3
16:49 Live Demo Part 2: Clean Forwarding, Split-Horizon Rewrites & 4/4 C2 Sinkhole
18:34 Live Demo Part 3: Live Anti-Bypass nftables Counters, REST Stats & 6/6 PASS
20:11 Wire-Level PCAP Forensics & Enterprise DNS Security Troubleshooting
22:33 Enterprise Anycast HA DNS Firewall Architecture, Replication Kit & Outro

Lab Package Contents:
• gns3/adguardhome-dns-firewall-sinkhole.gns3project (115 KB portable GNS3 import)
• configs/ (AdGuardHome.yaml, edge-frr-nftables.conf, edge-frr.conf, wan-iosv.cfg, upstream_dns.py)
• scripts/ (build_gns3_lab.py, deploy_lab.py, verify.py, capture_iosv_screens.py)
• captures/ (verify-output.txt, adguard-stats.json, adguard-querylog.json, upstream-dns.jsonl, adguard-dns-firewall.pcap, WAN-IOSv-boot.png)

## Contents

- `README.md`
- `adguardhome-dns-firewall-sinkhole-chapters.txt`
- `adguardhome-dns-firewall-sinkhole-youtube-description.txt`
- `configs/AdGuardHome.yaml`
- `configs/edge-frr-nftables.conf`
- `configs/edge-frr.conf`
- `configs/upstream_dns.py`
- `configs/wan-iosv.cfg`
- `demo-walkthrough.md`
- `gns3/adguardhome-dns-firewall-sinkhole.gns3`
- `gns3/adguardhome-dns-firewall-sinkhole.gns3project`
- `gns3/topology.json`
- `gns3/topology.png`
- `gns3/topology.svg`
- `scripts/build_gns3_lab.py`
- `scripts/capture_iosv_screens.py`
- `scripts/deploy_lab.py`
- `scripts/verify.py`

These files accompany the video on the Network Technician channel.
