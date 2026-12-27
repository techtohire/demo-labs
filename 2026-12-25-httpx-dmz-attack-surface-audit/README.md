# ProjectDiscovery httpx v1.13.1 Routed DMZ Attack-Surface Discovery & nftables Hardening Audit Lab

Watch the demo: https://www.youtube.com/watch?v=Gje2TRdLvfE

## Overview

Comprehensive hands-on live Open-Source Security Tools masterclass in GNS3 powered by ProjectDiscovery httpx (projectdiscovery/httpx — 10,784+ stars on GitHub). Run external HTTP/HTTPS fingerprinting and TLS 1.3 certificate extraction across a real cross-vendor OSPF Area 0 perimeter (Edge-FRR + Cisco IOSv 15.9 QEMU Core-IOSv), expose 4 DMZ services, apply live nftables hardening, and prove a 75% attack-surface reduction (4 to 1 hardened HTTPS port). Pre-hardening httpx discovery exposes all 4 DMZ services (:80 Apache/2.4.49 + PHP/7.4.33, :8080 Swagger Express/Uvicorn, :8443 Hardened TLS 1.3 HSTS, and :9090 Prometheus Debug Pprof); post-hardening, only TCP/8443 is permitted while shadow ports {80, 8080, 9090} are dropped.

Upstream open-source project: ProjectDiscovery httpx on GitHub: https://github.com/projectdiscovery/httpx

## Contents

- scripts/ — build_gns3_lab.py, capture_iosv_screens.py, deploy_lab.py, verify.py
- configs/ — core-iosv.cfg, dmz_services.py, edge-frr.conf, edge-frr-nftables-hardened.conf
- gns3/ — httpx-dmz-attack-surface-audit.gns3, httpx-dmz-attack-surface-audit.gns3project, topology.json, topology.png, topology.svg
- demo-walkthrough.md
- httpx-dmz-attack-surface-audit-chapters.txt
- httpx-dmz-attack-surface-audit-youtube-description.txt

These files accompany the video on the Network Technician channel.
