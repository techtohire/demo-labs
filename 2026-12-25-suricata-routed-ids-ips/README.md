# Suricata Routed Enterprise IDS/IPS & Zone Segmentation Lab

Watch the demo: https://www.youtube.com/watch?v=ATeYs3WKKfM

## Overview

Hands-on live GNS3 security lab deploying Suricata inside a real multi-zone routed enterprise network. Instead of replaying offline PCAPs on a single host, every packet traverses three FRR eBGP Autonomous Systems (AS 65100, AS 65150, AS 65200) and a stateful default-drop nftables zone firewall on IDS-FW.

What you will learn and replicate:
- Multi-zone GNS3 topology with WAN, DMZ, Corp, and OOB management segmentation
- FRR eBGP dynamic route exchange across Edge-R1, IDS-FW, and Core-R2
- Passive AF_PACKET IDS inspection across both North-South and East-West links
- Why directory traversal rules require http.uri.raw instead of normalized http.uri
- Switching Suricata + nftables into live inline NFQUEUE IPS mode to actively drop SQL Injection while keeping legitimate HTTP online

Upstream open-source project: Suricata on GitHub: https://github.com/OISF/suricata

## Contents

- README.md — this file
- demo-walkthrough.md
- scripts/ — attack_replay.py, build_gns3_lab.py, deploy_lab.py, verify.py
- configs/ — Core-R2-frr.conf, Edge-R1-frr.conf, IDS-FW-frr.conf, IDS-FW-nftables.sh, corp-app-server.py, dmz-web-server.py, suricata-lab.yaml, suricata-local.rules
- gns3/ — suricata-routed-ids-ips.gns3, suricata-routed-ids-ips.gns3project, topology.json, topology.png, topology.svg, startup-configs/Core-R2.cfg, startup-configs/Edge-R1.cfg, startup-configs/IDS-FW.cfg

These files accompany the video on the Network Technician channel.
