# Squid Zero-Trust Egress Forward Proxy, Domain Allowlist & Method Control Lab

Watch the demo: https://www.youtube.com/watch?v=Usiv-xeHUxk

## Overview

Watch a 100% REAL, un-doctored GNS3 lab installing Squid v5.5, Prometheus v3.2.1 & Grafana OSS v11.5.2 live over GNS3 NAT, proving forced-proxy perimeter firewalling (direct LAN->WAN bypass DROPPED in kernel!), allowlisting trusted domains (200 OK) while blocking C2/Exfil/POST uploads (403 TCP_DENIED), touring BOTH live Prometheus & Grafana Web GUIs in real Google Chrome, and testing your mastery with a 3-question Quiz!

## Contents

- `scripts/` — build_gns3_lab.py, setup_lab.py, verify.py
- `configs/` — squid.conf, wan_targets.py
- `gns3/` — squid-egress-allowlist-proxy-acl.gns3, squid-egress-allowlist-proxy-acl.gns3project, topology.json, topology.png, topology.svg
- `README.md` (this file)
- `demo-walkthrough.md`
- `squid-egress-allowlist-proxy-acl-chapters.txt`
- `squid-egress-allowlist-proxy-acl-youtube-description.txt`

These files accompany the video on the Network Technician channel.
