# Slack Nebula Zero-Trust Encrypted Overlay Mesh & Cryptographic Group Firewall Lab

Watch the demo: https://www.youtube.com/watch?v=4rsNgpl4fJk

## Overview

Comprehensive hands-on live Zero-Trust networking masterclass in GNS3 powered by Slack Nebula (slackhq/nebula — 18,676+ stars on GitHub)! Build a multi-site peer-to-peer encrypted overlay mesh across an untrusted ISP core router with offline Ed25519 certificate identities, Noise Protocol UDP/4242 encryption, cryptographic group micro-segmentation, raw WAN underlay isolation, and live ISP-Core PCAP encryption proof!

What You Will Master & Replicate:
• 6-node multi-site WAN underlay (`198.51.100.0/24`, `203.0.113.0/24`, `192.0.2.0/24`, `198.18.0.0/24`) + encrypted `10.200.0.0/24` `nebula1` TUN mesh
• Offline Ed25519 CA & signed host certificates binding immutable overlay IPs + security groups (`lighthouse`, `web`, `db`, `contractor`)
• Critical Nebula YAML firewall gotcha: `groups: [a, b]` means logical AND — use separate `group:` rules for logical OR!
• Underlay isolation: binding DB-Vault strictly to `10.200.0.20:5432` (`nebula1`) so raw WAN `192.0.2.10:5432` is completely unreachable
• Live ISP-Core wire capture (`nebula-encrypted-wan.pcap`) proving 31/33 encrypted UDP/4242 Noise packets & ZERO plaintext leakage!

Upstream Open-Source Project:
• Slack Nebula on GitHub: https://github.com/slackhq/nebula

## Contents

- README.md — this file
- demo-walkthrough.md
- scripts/ — build_gns3_lab.py, deploy_lab.py, verify.py
- configs/ — ISP-Core-frr.conf, nebula-app-web.yaml, nebula-contractor.yaml, nebula-db-vault.yaml, nebula-lighthouse.yaml
- gns3/ — nebula-zerotrust-overlay-mesh.gns3, nebula-zerotrust-overlay-mesh.gns3project, startup-configs/ISP-Core.cfg, topology.json, topology.png, topology.svg

These files accompany the video on the Network Technician channel.
