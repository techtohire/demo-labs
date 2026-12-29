# Ansible Multi-Vendor 3-AS eBGP Automation & Idempotent Drift Remediation Lab (Arista cEOS + FRR)

Watch the demo: https://www.youtube.com/watch?v=z1T3u4ab4B0

## Overview

Comprehensive hands-on live Network Automation masterclass in GNS3 powered by Ansible (ansible/ansible — 72,067+ stars on GitHub)! Automate a real 3-Autonomous-System multi-vendor eBGP transit chain mixing Arista cEOS 4.37 (`DC-CEOS1` AS 65100) and FRR 10.3 Linux routers (`WAN-FRR1` AS 65200, `Branch-FRR2` AS 65300) using Jinja2 templates over OOB SSH + native `ansible.builtin.uri` Arista eAPI JSON-RPC, prove `changed=0` idempotency, assert multi-AS paths & 0% loss pings, and catch/heal live drift via `--check --diff`!

What You Will Master & Replicate:
• 6-node multi-vendor GNS3 topology separating OOB management (`10.97.0.0/24`) from 3-AS eBGP (`AS 65100 ↔ AS 65200 ↔ AS 65300`)
• Declarative `inventory.ini`, `group_vars_all.yml` Source of Truth & `frr.conf.j2` Jinja2 template
• Hybrid agentless automation: SSH + Jinja2 on FRR paired with native `ansible.builtin.uri` eAPI JSON-RPC on Arista cEOS
• True idempotency proof (`changed=0` across all 3 heterogeneous routers on re-run)
• Automated operational verification (`audit_verify.yml`): exact AS Paths (`65200 65300` / `65200 65100`) & 0% loss DC-Tenant ↔ Branch-LAN pings
• Live manual drift injection caught non-destructively with `ansible-playbook --check --diff` & auto-healed back to `changed=0`!

Upstream Open-Source Project:
• Ansible on GitHub: https://github.com/ansible/ansible

Hands-On Courses & Resources:
• Udemy Classes: https://www.udemy.com/user/ccai/
• TechToHire Engineering Resources: https://www.techtohire.com/about

Chapters:
00:00 Intro: Ansible Multi-Vendor 3-AS eBGP Automation Masterclass
02:24 6-Node Multi-Vendor 3-AS eBGP Architecture & OOB Management Blueprint
04:35 Hop-by-Hop Walk #1: Hybrid Ansible OOB Provisioning (SSH + Arista eAPI)
06:16 Hop-by-Hop Walk #2: 3-AS eBGP Propagation & DC-Tenant → Branch-LAN Ping
08:12 Deep Dive: Ansible Inventory, YAML Source of Truth & FRR Jinja2 Template
09:30 Deep Dive: Inside provision.yml (Idempotency, Check Mode & Arista eAPI URI)
11:01 Deep Dive: Declarative Operational Assertions Inside audit_verify.yml
12:44 Live Demo Part 1: Multi-Vendor Provisioning & Proving True changed=0 Idempotency
13:58 Live Demo Part 2: 3-AS eBGP Convergence & Bidirectional Tenant Ping Audit
15:24 Live Demo Part 3: Live Drift Injection, --check --diff Catch & Auto-Healing (6/6)
16:54 Cross-Vendor eBGP PCAP Forensics & Ansible Troubleshooting Playbook
18:45 Enterprise NetDevOps Scaling (AWX/AAP + Vault + GitOps), Kit & Outro

Lab Package Contents:
• gns3/ansible-multivendor-bgp-automation.gns3project (portable GNS3 import)
• configs/ (inventory.ini, group_vars_all.yml, frr.conf.j2, provision.yml, audit_verify.yml)
• scripts/ (build_gns3_lab.py, deploy_lab.py, verify.py)
• captures/ (verify-output.txt, ansible-drift-diff.txt, ansible-ebgp-3as.pcap)

## Contents

- `README.md`
- `ansible-multivendor-bgp-automation-chapters.txt`
- `ansible-multivendor-bgp-automation-youtube-description.txt`
- `configs/audit_verify.yml`
- `configs/frr.conf.j2`
- `configs/group_vars_all.yml`
- `configs/inventory.ini`
- `configs/provision.yml`
- `demo-walkthrough.md`
- `gns3/ansible-multivendor-bgp-automation.gns3`
- `gns3/ansible-multivendor-bgp-automation.gns3project`
- `gns3/topology.json`
- `gns3/topology.svg`
- `scripts/build_gns3_lab.py`
- `scripts/deploy_lab.py`
- `scripts/verify.py`

These files accompany the video on the Network Technician channel.
