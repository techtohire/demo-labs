# Cisco pyATS 26.11 & Genie Pre/Post-Change Operational Snapshot Diff Lab

Watch the demo: https://www.youtube.com/watch?v=ZHNP2RFHUPE

## Overview

Network Automation — Cisco pyATS 26.11 & Genie Pre/Post-Change Operational Diff

Hands-on GNS3 live lab walkthrough covering Network Automation with full automated verification and wire packet capture proof.

Upstream GitHub Repository: https://github.com/CiscoTestAutomation/pyats

Chapters:
00:00 Introduction & The Ping-Only Trap
02:52 Core Concepts & pyATS Change-Gate Flowchart
05:25 7-Node Multi-Vendor GNS3 Ring Architecture
06:28 Packet Walk 1 — Silent 1-Line Bug Masked by Passing Ping
07:46 Packet Walk 2 — pyATS/Genie Catching Regression & Rollback Parity
08:40 Config Files & pyATS Change-Gate Walkthrough
10:41 Live Lab — Baseline Ring & Golden Pre-Change Snapshot
12:46 Live Proof — Ping Passes 0% Loss While pyATS Gate FAILS!
14:44 Live Troubleshooting & 1-Line Rollback Verification
16:29 Light-Theme pyATS Change-Gate Diff Portal
18:11 Knowledge Check Quiz (5 Questions)
20:46 Summary & Next Steps

## Contents

- `scripts/build_gns3_lab.py`
- `scripts/change_gate.py`
- `scripts/pyats_diff_portal.py`
- `scripts/run_demo_steps.sh`
- `scripts/setup_lab.py`
- `scripts/verify.py`
- `configs/core2-change-and-rollback.ios`
- `configs/testbed.yaml`
- `gns3/pyats-genie-pre-post-change-snapshot-diff-lab.gns3project`
- `gns3/topology.json`
- `gns3/topology.svg`
- `demo-walkthrough.md`
- `pyats-genie-pre-post-change-snapshot-diff-lab-chapters.txt`
- `pyats-genie-pre-post-change-snapshot-diff-lab-youtube-description.txt`

These files accompany the video on the Network Technician channel.
