# PyInfra v3.11.3 Multi-Router 3-AS eBGP Automation, --dry --diff Audit & Drift Remediation Lab

Watch the demo: https://www.youtube.com/watch?v=M5FqoktxXDk

## Overview

Comprehensive hands-on live Network Automation masterclass in GNS3 powered by PyInfra (pyinfra-dev/pyinfra — 6,185+ stars on GitHub)! Provision, validate, audit, and auto-heal a real 3-Autonomous-System FRR eBGP fabric (AS 65401 ↔ AS 65402 ↔ AS 65403) over an isolated out-of-band SSH management plane in just 2.1 seconds — including zero-change idempotency, surgical `--dry --diff` drift detection, and two critical real-world FRR/Alpine automation lessons!

What You Will Master & Replicate:
• Isolated OOB SSH automation plane (`10.140.99.0/24`) managing 3 FRR autonomous systems (`AS 65401`, `AS 65402`, `AS 65403`) in parallel
• Pure-Python inventory (`inventory.py`), deterministic Jinja2 eBGP + `EBGP-POLICY` template (`frr.conf.j2`), and conditional `frr-reload.py` deploys (`deploy_ebgp.py`)
• Blazing-fast parallel execution: all 3 routers converged in **2.1 seconds** + **3/3 `No changes`** zero-reload idempotency on Run #2!
• Two real production gotchas solved live: Alpine OpenSSH `internal-sftp` setup + why `vtysh write memory` breaks FRR GitOps idempotency!
• Surgical `pyinfra --dry --diff` drift catch isolating rogue `ROGUE-LEAK` prefix-list tamper ONLY on `AS65402-Core` (`10.140.99.12`) + automated self-healing back to 3/3 `No changes`!
• Exact 3-AS BGP paths (`65402 65403` & `65402 65401`), 0% loss end-to-end pings & 303 KB live SSH PCAP forensics!

Upstream Open-Source Project:
• PyInfra on GitHub: https://github.com/pyinfra-dev/pyinfra

Hands-On Courses & Resources:
• Udemy Classes: https://www.udemy.com/user/ccai/
• TechToHire Engineering Resources: https://www.techtohire.com/about

Chapters:
00:00 Intro: PyInfra Multi-Router 3-AS eBGP Automation & Drift Masterclass
02:34 OOB SSH Automation Plane & 3-AS eBGP Data-Plane Architecture
04:38 Hop-by-Hop Walk #1: Parallel PyInfra SSH Provisioning & 3-AS eBGP Convergence
07:09 Hop-by-Hop Walk #2: Rogue Drift Injection, --dry --diff Catch & Auto-Healing
09:08 Two Real-World Engineering Gotchas Solved Live (Alpine SFTP & FRR write memory)
11:02 Deep Dive: Pure-Python Inventory (inventory.py) & Jinja2 eBGP Template (frr.conf.j2)
12:53 Deep Dive: Idempotent PyInfra Deploy Script (deploy_ebgp.py) & Shared Op Names
14:18 Live Demo Part 1: 2.1-Second Parallel Provisioning & Zero-Change Idempotency
15:46 Live Demo Part 2: 3-AS eBGP Route Tables, AS Paths & End-to-End Reachability
17:40 Live Demo Part 3: Surgical --dry --diff Drift Catch, Auto-Heal & 6/6 PASS
19:12 Wire-Level SSH PCAP Forensics & PyInfra Network Automation Troubleshooting
20:54 Enterprise GitOps PyInfra CI/CD Architecture, Replication Kit & Outro

Lab Package Contents:
• gns3/pyinfra-multirouter-ebgp-automation.gns3project (43 KB portable GNS3 import)
• configs/ (inventory.py, frr.conf.j2, deploy_ebgp.py)
• scripts/ (build_gns3_lab.py, deploy_lab.py, verify.py)
• captures/ (verify-output.txt, pyinfra-run1.txt, pyinfra-dry-diff.txt, pyinfra-ebgp-automation.pcap)

## Contents

- `README.md` — this file
- `demo-walkthrough.md` — step-by-step lab walkthrough
- `pyinfra-multirouter-ebgp-automation-chapters.txt` — video chapter timestamps
- `pyinfra-multirouter-ebgp-automation-youtube-description.txt` — the video's YouTube description text
- `scripts/` — `build_gns3_lab.py`, `deploy_lab.py`, `verify.py`
- `configs/` — `deploy_ebgp.py`, `frr.conf.j2`, `inventory.py`
- `gns3/` — `pyinfra-multirouter-ebgp-automation.gns3`, `pyinfra-multirouter-ebgp-automation.gns3project`, `topology.json`, `topology.png`, `topology.svg`

These files accompany the video on the Network Technician channel.
