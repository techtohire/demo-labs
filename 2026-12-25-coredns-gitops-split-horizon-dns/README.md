# CoreDNS v1.15.0 GitOps Split-Horizon DNS, Zero-Restart Zone Hot-Reload & Prometheus Metrics Lab

Watch the demo: https://www.youtube.com/watch?v=mMiFHa4v7bM

## Overview

CoreDNS v1.15.0 + Prometheus + Grafana OSS GitOps Split-Horizon DNS Masterclass (Live GNS3 Lab #22 — 3 Live Installs & 2 Real Chrome Web GUIs!)

Build and verify a live-internet GitOps DNS-as-Code infrastructure in GNS3 featuring CNCF CoreDNS v1.15.0 (14,540★), Prometheus v3.2.1, and Grafana OSS v11.5.2! Watch real un-doctored GNS3 consoles install all three products live over GNS3 NAT, serve CEL source-CIDR split-horizon views (.220.50 internally vs 10.220.20.50 externally) + weighted 60/40 SRV discovery, inspect live per-view Prometheus (:9090) & Grafana (:3000) NXDOMAIN dashboards in Google Chrome, perform a same-PID 2-second GitOps zone hot-reload, and test your knowledge with a 3-question Quiz!

Upstream Open-Source Project:
- coredns/coredns: https://github.com/coredns/coredns

## Contents

- scripts/ — build_gns3_lab.py, deploy_lab.py, verify.py
- configs/ — Corefile, core-frr.conf, db.external, db.internal
- gns3/ — coredns-gitops-split-horizon-dns.gns3, coredns-gitops-split-horizon-dns.gns3project, topology.json, topology.png, topology.svg
- coredns-gitops-split-horizon-dns-chapters.txt
- coredns-gitops-split-horizon-dns-youtube-description.txt
- demo-walkthrough.md

These files accompany the video on the Network Technician channel.
