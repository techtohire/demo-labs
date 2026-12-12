# Hermes Agent (Nous Research) Self-Improving NetOps Lab + Colab GPU Ollama

Hands-on lab files demonstrating **Nous Research Hermes Agent v1.0.2** (MIT) running against our isolated multi-vendor GNS3 topology (Cisco IOSvL2 `access-sw-01`, Cisco IOSv `core-rtr-01`, Palo Alto PA-VM 11.0.2 `fw-edge-01`, and NetBox 4.7.7) powered by a free Google Colab Tesla T4 GPU Ollama backend via a local loopback proxy (`http://127.0.0.1:11435/v1`).

## Upstream Project
- Hermes Agent (Nous Research): https://github.com/NousResearch/hermes-agent

## Included Files (Lab-Only, No Upstream Clones)
- `docs/architecture.html` — Interactive 4-stage SVG architecture flowchart (keys `1`–`4` focus stages, `0` reset)
- `scripts/hermes_faults.py` — Two distinct live L2 fault scenarios (`--break-trunk` for Session 1, `--break-port` for Session 2) plus audited Ansible remediation (`--fix`)
- `scripts/netops_read.py` — Read-only multi-vendor telemetry inspector with hard-blocked `--mutate` (`PERMISSION_DENIED`)

## Safety & Lab Scope
All devices and synthetic RFC 5737 subnets (`192.0.2.0/25`, `198.51.100.0/24`, `203.0.113.0/24`) exist strictly inside an isolated local GNS3 lab VM.
