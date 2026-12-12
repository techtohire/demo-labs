# OpenClaw Hardened Self-Hosted AI Agent for Multi-Vendor NetOps (Colab GPU Ollama)

Hands-on lab files for running **OpenClaw 2026.12** safely against a live multi-vendor GNS3 topology (Cisco IOSvL2 `access-sw-01`, Cisco IOSv `core-rtr-01`, Palo Alto Networks PA-VM 11.0.2 `fw-edge-01`, and NetBox 4.7.7) using an open-weights **`qwen3:14b`** model hosted on a free Google Colab Tesla T4 GPU via a local loopback proxy (`http://127.0.0.1:11435`).

## Upstream Project
- OpenClaw: https://github.com/openclaw/openclaw

## Included Files (Lab-Only, No Upstream Clones)
- `docs/architecture.html` — Interactive 4-stage SVG architecture flowchart (press keys `1`–`4` to focus stages, `0` to reset)
- `skills/netops-guardian/SKILL.md` — Custom modular OpenClaw workspace skill enforcing read-only multi-vendor diagnostics and structured 4-section RCA
- `scripts/netops_read.py` — Allowlisted read-only telemetry helper (`--status`) with a hard-coded `--mutate` -> `PERMISSION_DENIED` guardrail
- `scripts/fault_lab.py` — Injects a realistic silent Layer-2 trunk VLAN 250 outage (`--break`) and remediates cleanly via audited NetBox + Ansible (`--fix`)

## Safety & Lab Scope
All devices, credentials, and RFC 5737 documentation IP subnets (`192.0.2.0/25`, `198.51.100.0/24`, `203.0.113.0/24`) exist strictly inside an isolated local GNS3 lab VM. Never run autonomous agents with unrestricted shell access against production networks.
