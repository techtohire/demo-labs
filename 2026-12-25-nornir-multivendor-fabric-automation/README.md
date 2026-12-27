# Nornir v3.7.0 Concurrent 3-Vendor OSPF Automation, Git Backup & Drift Remediation Lab

Watch the demo: https://www.youtube.com/watch?v=0X4eyLHv-jU

## Overview

Comprehensive hands-on Network Automation masterclass in GNS3 powered by Nornir v3.7.0 (nornir-automation/nornir — 1,647+ stars on GitHub)! Watch 100% real, un-doctored GNS3 device consoles across Nornir-Ctrl, Arista cEOS 4.37.0F, FRRouting, and Cisco IOSv 15.9 (QEMU) as we install Nornir live over GNS3 NAT, concurrently provision 3-vendor OSPF Area 0 via Jinja2 templates in parallel threads, verify FULL cross-vendor adjacencies and 0% loss end-to-end Loopback ping, commit automated Git backups, catch live dual-vendor rogue drift with colored Git diffs, and execute closed-loop auto-remediation!

What you will learn and replicate:
- 5-node 3-vendor GNS3 fabric: Cisco-IOSv-R1 (QEMU) ↔ Arista-cEOS-R2 ↔ FRR-R3 + isolated OOB Management plane + live GNS3 NAT internet
- Live Nornir v3.7.0 + nornir-netmiko + Jinja2 installation with the real-world Paramiko versions before 4 Cisco IOSv KEX fix
- Concurrent 10-worker multithreaded Jinja2 provisioning across Cisco IOS, Arista EOS, and Linux FRRouting
- Real Arista cEOS CLI & FRR vtysh verification proving FULL OSPF Area 0 adjacencies & 0% loss end-to-end Loopback ping
- Automated Git configuration backup, live dual-vendor drift injection, colored git diff, surgical self-healing & OOB SSH wire PCAP + 3-Question Knowledge Check Quiz!

Upstream open-source project: Nornir on GitHub: https://github.com/nornir-automation/nornir

## Contents

- README.md — this file
- demo-walkthrough.md
- scripts/ — build_gns3_lab.py, deploy_lab.py, verify.py
- configs/ — config.yaml, defaults.yaml, groups.yaml, hosts.yaml, nornir_runner.py, templates/arista_eos.j2, templates/cisco_ios.j2, templates/linux_frr.j2
- gns3/ — nornir-multivendor-fabric-automation.gns3, nornir-multivendor-fabric-automation.gns3project, topology.json, topology.png, topology.svg

These files accompany the video on the Network Technician channel.
