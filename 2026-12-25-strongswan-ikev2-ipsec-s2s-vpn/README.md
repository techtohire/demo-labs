# strongSwan IKEv2 / IPsec Site-to-Site Encrypted Tunnel Lab

Watch the demo: https://www.youtube.com/watch?v=GIdUGTZGDrM

## Overview

Watch real, un-doctored GNS3 device screens and real Google Chrome Web GUIs as we install strongSwan, Prometheus v3.2.1 (:9090), and Grafana OSS v11.5.2 (:3000) live from the internet! Negotiate an IKEv2 AES-256-GCM tunnel across a blind ISP with zero private routes, send confidential SiteA -> SiteB HTTP payloads across kernel XFRM ESP, tour real Prometheus & Grafana ESP telemetry dashboards in Chrome, prove 0 cleartext payload leaks on ISP tcpdump, and test yourself with a 3-question Quiz!

## Contents

- `scripts/` — build_gns3_lab.py, setup_lab.py, verify.py
- `configs/` — sitea-swanctl.conf, siteb-swanctl.conf
- `gns3/` — strongswan-ikev2-ipsec-s2s-vpn.gns3, strongswan-ikev2-ipsec-s2s-vpn.gns3project, topology.json, topology.png, topology.svg
- `README.md` (this file)
- `demo-walkthrough.md`
- `strongswan-ikev2-ipsec-s2s-vpn-chapters.txt`
- `strongswan-ikev2-ipsec-s2s-vpn-youtube-description.txt`

These files accompany the video on the Network Technician channel.
