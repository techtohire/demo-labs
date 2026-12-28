# Chisel SSH-over-HTTP Zero-Inbound Reverse Tunnel & Regex ACL Lab

Watch the demo: https://www.youtube.com/watch?v=FGjebRWHtqQ

## Overview

Chisel v1.13.1 SSH-over-HTTP Reverse Tunnel with Fingerprint Pinning & Zero-Inbound Firewall + Prometheus & Grafana OSS — Real-Screen GNS3 Masterclass (#61)

Watch a 100% REAL, un-doctored GNS3 lab installing Chisel v1.13.1, Prometheus v3.2.1 & Grafana OSS v11.5.2 live over GNS3 NAT, publishing a loopback-only 127.0.0.1:8080 app through a zero-inbound Edge-FRR-FW using pinned SSH fingerprints & regex port ACLs, proving WAN probes to LAN & :8000 DROP cold while :18080 returns 200 OK, touring BOTH live Prometheus & Grafana Web GUIs in real Google Chrome, and testing your mastery with a 3-question Quiz!

## Contents

- scripts/ — build_gns3_lab.py, setup_lab.py, verify.py
- configs/ — edge-firewall.sh, users.json
- gns3/ — chisel-ssh-http-reverse-tunnel-acl.gns3, chisel-ssh-http-reverse-tunnel-acl.gns3project, topology.json, topology.png
- chisel-ssh-http-reverse-tunnel-acl-chapters.txt
- chisel-ssh-http-reverse-tunnel-acl-youtube-description.txt
- demo-walkthrough.md

These files accompany the video on the Network Technician channel.
