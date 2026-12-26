# NAPALM Transactional eBGP Spine-Leaf Automation, Compliance & Rollback Lab (Arista cEOS)

Watch the demo: https://www.youtube.com/watch?v=uYsda_wQuWQ

## Overview

Comprehensive hands-on live Data Center Spine-Leaf automation masterclass in GNS3 powered by NAPALM (napalm-automation/napalm — 2,532+ stars on GitHub) over Arista cEOS eAPI! Move beyond fragile line-by-line SSH scripts into true transactional network automation: candidate staging, pre-commit diffs, vendor-agnostic BGP getters, declarative YAML compliance validation, and one-line atomic `device.rollback()`!

What You Will Master & Replicate:
• 6-node RFC 7938 Arista cEOS eBGP Spine-Leaf fabric (`SPINE-1` AS 65000, `LEAF-1` AS 65001, `LEAF-2` AS 65002)
• Transactional `load_merge_candidate()` → `compare_config()` → `commit_config()` over Arista eAPI JSON-RPC (`pyeapi`)
• Vendor-agnostic operational getters (`get_facts()`, `get_bgp_neighbors()`, `device.ping()`)
• Declarative operational assertions via `compliance_report()` against YAML policy (`complies=True, skipped=[]`)
• Live atomic `Loopback999` commit → one-line `device.rollback()` test + 0% loss Tenant-A (`10.61.10.1`) → Tenant-B (`10.62.20.1`) ping
• Real Alpine 3.16 gotcha solved (`pyparsing>=3`), live `tshark` eBGP PCAP forensics & NetDevOps CI/CD scaling!

Upstream Open-Source Project:
• NAPALM on GitHub: https://github.com/napalm-automation/napalm

## Contents

- README.md — this file
- demo-walkthrough.md
- scripts/ — bootstrap_lab.py, build_gns3_lab.py, napalm_workflow.py, verify.py
- configs/ — LEAF-1-running.cfg, LEAF-2-running.cfg, SPINE-1-running.cfg, candidates/LEAF-1.cfg, candidates/LEAF-2.cfg, candidates/SPINE-1.cfg, compliance-spine1.yaml
- gns3/ — napalm-ceos-ebgp-fabric.gns3, napalm-ceos-ebgp-fabric.gns3project, startup-configs/LEAF-1.cfg, startup-configs/LEAF-2.cfg, startup-configs/SPINE-1.cfg, topology.json, topology.png, topology.svg

These files accompany the video on the Network Technician channel.
