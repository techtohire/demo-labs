# Netmiko Multi-Vendor Network Automation & Config Drift Remediation Lab (Cisco IOSv + Arista cEOS)

Watch the demo: https://www.youtube.com/watch?v=b3l6tg40tBE

## Overview

Hands-on live multi-vendor network automation lab in GNS3 powered by Netmiko. Watch a single Python controller concurrently provision, back up, parse OSPF telemetry via TextFSM, detect unauthorized configuration drift, and auto-remediate a live 4-node ring mixing Cisco IOSv 15.9 and Arista cEOS-lab.

What you will learn and replicate:
- Multi-vendor GNS3 topology with isolated OOB management plane (10.99.0.0/24) + OSPF Area 0 ring
- Concurrent multi-threaded SSH provisioning across cisco_ios and arista_eos
- Structured operational parsing with Netmiko use_textfsm=True + ntc-templates
- Live rogue NTP & SNMP removal drift injection, unified diff reporting, and automated remediation
- Real-world gotchas solved: pinning paramiko for Cisco IOSv 15.9 SSH KEX & Arista cEOS kernel eth0 OOB config

Upstream open-source project: Netmiko on GitHub: https://github.com/ktbyers/netmiko

## Contents

- README.md — this file
- demo-walkthrough.md
- scripts/ — bootstrap_lab.py, build_gns3_lab.py, netmiko_automation.py, verify.py
- configs/ — CEOS-S1-running.cfg, CEOS-S2-running.cfg, IOS-R1-running.cfg, IOS-R2-running.cfg, inventory.yaml, templates/arista_eos.j2, templates/cisco_ios.j2
- gns3/ — netmiko-multivendor-ospf-bgp-drift.gns3, netmiko-multivendor-ospf-bgp-drift.gns3project, topology.json, topology.png, topology.svg, startup-configs/CEOS-S1.cfg, startup-configs/CEOS-S2.cfg, startup-configs/IOS-R1.cfg, startup-configs/IOS-R2.cfg

These files accompany the video on the Network Technician channel.
