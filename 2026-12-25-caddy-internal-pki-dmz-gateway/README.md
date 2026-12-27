# Caddy v2.11.9 Automatic Internal PKI, Active HA Failover & Zero-Downtime Admin API Lab

**Watch the demo:** https://www.youtube.com/watch?v=1qIwrG-5V_E

## Overview

Comprehensive hands-on Network Security masterclass in GNS3 powered by Caddy v2.11.9 (caddyserver/caddy — 80,473+ stars on GitHub)! Watch 100% real, un-doctored GNS3 device consoles over a live GNS3 NAT internet uplink as we install Caddy from scratch, auto-mint an Internal Root CA with just two words (tls internal), verify automatic HTTP 308 redirects & hardened HSTS/CSP headers, balance traffic across App-Blue & App-Green, kill App-Blue live to prove zero-502 active failover, and hot-reload a 403 security policy via Caddy's :2019/load Admin API with the exact same PID!

What You Will Master & Replicate:
• 5-node 3-zone HA DMZ fabric: WAN-Client ↔ Edge-FRR ↔ Caddy-GW (v2.11.9) ↔ App-Blue & App-Green + live GNS3 NAT
• Automatic Internal PKI (tls internal) verified live with OpenSSL and strict curl --cacert validation
• Hardened TLS headers (HSTS, CSP, X-Frame-Options DENY, -Server banner strip) & automatic HTTP -> HTTPS 308 upgrade
• Live backend crash -> sub-3s active /health failover (8/8 App-Green, ZERO 502 errors!)
• Zero-downtime Admin API (:2019/load) same-PID policy hot-reload, structured JSON access logs, wire PCAP & 3-Question Quiz!

Upstream Open-Source Project:
• Caddy on GitHub: https://github.com/caddyserver/caddy

## Contents

- `demo-walkthrough.md` — step-by-step lab walkthrough
- `caddy-internal-pki-dmz-gateway-chapters.txt` — video chapter timestamps
- `caddy-internal-pki-dmz-gateway-youtube-description.txt` — the video's YouTube description
- `scripts/` — GNS3 lab build, deployment, and verification scripts
  - `scripts/build_gns3_lab.py`
  - `scripts/deploy_lab.py`
  - `scripts/verify.py`
- `configs/` — gateway, backend, and edge router configuration
  - `configs/Caddyfile.base`
  - `configs/Caddyfile.hardened`
  - `configs/app_backend.py`
  - `configs/edge-frr.conf`
- `gns3/` — GNS3 project and topology files
  - `gns3/caddy-internal-pki-dmz-gateway.gns3`
  - `gns3/caddy-internal-pki-dmz-gateway.gns3project`
  - `gns3/topology.json`
  - `gns3/topology.png`
  - `gns3/topology.svg`

These files accompany the video on the Network Technician channel.
