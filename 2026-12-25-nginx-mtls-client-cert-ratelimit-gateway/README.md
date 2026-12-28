# NGINX TLS 1.3 Mutual TLS Gateway & Per-IP Rate Limit Lab

Watch the demo: https://www.youtube.com/watch?v=37BaJ--isBM

## Overview

Watch real, un-doctored GNS3 device screens and real Google Chrome Web GUIs as we install NGINX + OpenSSL PKI, Prometheus v3.2.1 (:9090), and Grafana OSS v11.5.2 (:3000) live from the internet! Enforce fail-closed TLS 1.3 mTLS rejecting missing certs, rogue self-signed certs & TLS 1.2 downgrades, propagate verified X-Client-DN to Private-App, throttle rapid bursts with HTTP 429, tour real Prometheus & Grafana security dashboards in Chrome, and test yourself with a 3-question Quiz!

## Contents

- `scripts/` — build_gns3_lab.py, setup_lab.py, verify.py
- `configs/` — nginx-mtls.conf, private_app.py
- `gns3/` — nginx-mtls-client-cert-ratelimit-gateway.gns3, nginx-mtls-client-cert-ratelimit-gateway.gns3project, topology.json, topology.png, topology.svg
- `demo-walkthrough.md`
- `nginx-mtls-client-cert-ratelimit-gateway-chapters.txt`
- `nginx-mtls-client-cert-ratelimit-gateway-youtube-description.txt`
- `README.md` (this file)

These files accompany the video on the Network Technician channel.
