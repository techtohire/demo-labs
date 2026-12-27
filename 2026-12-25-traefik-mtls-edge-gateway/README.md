# Traefik v3.8.3 Zero-Trust mTLS Edge Gateway, Rate-Limiting & IP-Allowlist Lab

Watch the demo: https://www.youtube.com/watch?v=FLBbk7gdRmQ

## Overview

Comprehensive hands-on live Network Security masterclass in GNS3 powered by Traefik v3.8.3. Build a 3-zone routed DMZ (WAN ↔ Edge-FRR ↔ DMZ Traefik-GW ↔ Internal App LAN), mint an Enterprise Root CA and 4 distinct X.509 certificates, enforce fail-closed Mutual TLS (`tls.options.default` + `RequireAndVerifyClientCert`), trigger burst HTTP 429 token-bucket rate limiting, lock down `/admin` with CIDR IP allowlists, and verify all 6 assertions live with JSON access logs and a wire PCAP.

## Contents

- `scripts/` — build_gns3_lab.py, deploy_lab.py, verify.py
- `configs/` — backend_api.py, dynamic.yml, edge-frr.conf, traefik.yml
- `gns3/` — topology.json, topology.png, topology.svg, traefik-mtls-edge-gateway.gns3, traefik-mtls-edge-gateway.gns3project
- `demo-walkthrough.md`
- `traefik-mtls-edge-gateway-chapters.txt`
- `traefik-mtls-edge-gateway-youtube-description.txt`

These files accompany the video on the Network Technician channel.
