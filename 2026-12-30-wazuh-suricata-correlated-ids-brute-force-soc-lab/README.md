# Wazuh 4.10.6 + Host-Based Suricata 7 Correlated IDS & SSH Brute-Force Cisco IOSv Containment Lab

Watch the demo: https://www.youtube.com/watch?v=niS1f9UiqDg

## Overview

SOC Masterclass — Wazuh 4.10.6 + Host-Based Suricata 7 + Cisco IOSv Containment

Hands-on GNS3 live lab walkthrough covering Security Operations (SOC) with full automated verification and wire packet capture proof.

Upstream GitHub Repository: https://github.com/wazuh/wazuh

Chapters:
00:00 Introduction & 5-Question Framing
02:50 Core Concepts & Jargon Demystified
05:41 Lab Architecture & Topology
07:07 Packet Walk 1: Attack & Correlation
08:55 Packet Walk 2: Surgical Containment
10:27 Config Files & Syntax Walkthrough
13:25 Live Lab: Healthy Baseline
15:28 Live Lab: 2-Stage Attack & Containment
19:16 Live Troubleshooting, Rollback & Restore
21:19 Live Web UI: Wazuh Raw-Record Trace
23:22 Knowledge Check Quiz
28:19 Summary & Resources

Note: the generated Wazuh indexer SSL certificates are not included in this folder — they are regenerated at lab setup time by configs/wazuh-stack/generate-indexer-certs.yml (see configs/wazuh-stack/config/certs.yml).

## Contents

- demo-walkthrough.md
- wazuh-suricata-correlated-ids-brute-force-soc-lab-chapters.txt
- wazuh-suricata-correlated-ids-brute-force-soc-lab-youtube-description.txt
- scripts/build_gns3_lab.py
- scripts/run_demo_steps.sh
- scripts/setup_lab.py
- scripts/verify.py
- configs/Dockerfile.attacker
- configs/Dockerfile.dmz-app
- configs/cisco-dmz-fw.cfg
- configs/cisco-dmz-sw.cfg
- configs/local.rules
- configs/local_rules.xml
- configs/ossec-agent.conf
- configs/suricata.yaml
- configs/wazuh-stack/docker-compose.yml
- configs/wazuh-stack/generate-indexer-certs.yml
- configs/wazuh-stack/config/certs.yml
- configs/wazuh-stack/config/wazuh_cluster/wazuh_manager.conf
- configs/wazuh-stack/config/wazuh_dashboard/opensearch_dashboards.yml
- configs/wazuh-stack/config/wazuh_dashboard/wazuh.yml
- configs/wazuh-stack/config/wazuh_indexer/internal_users.yml
- configs/wazuh-stack/config/wazuh_indexer/wazuh.indexer.yml
- gns3/topology.json
- gns3/topology.svg
- gns3/wazuh-suricata-correlated-ids-brute-force-soc-lab.gns3project

These files accompany the video on the Network Technician channel.
