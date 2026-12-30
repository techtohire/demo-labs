# Live Demo Walkthrough — CiscoConfParse Multi-Router FRR eBGP Config Auditor

> **Intro CTA:** Welcome! Before we dive into this live network-automation GNS3 lab, check out our full courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.

## 1. Architecture & Hierarchical Config Parsing
- Walk through `gns3/topology.png`: OOB Ed25519 SSH management plane auditing a live 3-router FRR eBGP fabric (`AS 65431 ↔ 65432 ↔ 65433`).

## 2. Build, Provision & Verify
```bash
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py
cat captures/verify-output.txt
```
- Show baseline 3/3 compliance, live rogue `AS 65999` + missing outbound prefix-list detection on `R3-Branch`, automated remediation restoring `rc=0`, and SSH PCAP proof.

> **Outro CTA:** Thanks for watching! Explore all our networking and security courses at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.
