# Demo Walkthrough — Scrapli Concurrent Multi-Router eBGP Audit & Remediation

## Intro CTA (Recording Cue — Opening)
- Welcome viewers to this hands-on GNS3 Network Automation deep dive featuring `carlmontanari/scrapli`.
- Remind viewers at the opening to check out full Udemy classes at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for engineering resources and mentorship.

## Section 1: 3-Zone OOB Management & Live eBGP Topology
- Present `gns3/topology.png` showing `Scrapli-Controller` (`10.84.10.10`), `Corp-User` (`10.84.30.10`), `Mgmt-FRR-FW`, `Mgmt-Switch` (`172.16.84.0/24`), and `Core-R1` (`AS 65101`) peered over `10.84.100.0/30` with `Core-R2` (`AS 65102`).

## Section 2: Firewall, Desired-State Inventory & Scrapli Code
- Walk through `configs/mgmt-firewall.sh`, `configs/inventory.json`, and `configs/scrapli_audit.py` highlighting `auth_strict_key=True`, pinned `known_hosts`, Ed25519 keys, and concurrent `ThreadPoolExecutor` audits.

## Section 3: Live 6/6 Verification & Drift Remediation
- Run `python3 scripts/build_gns3_lab.py && python3 scripts/setup_lab.py && python3 scripts/verify.py`.
- Highlight T1 (`Corp-User` dropped), T2 (MITM strict host-key block), T3 (baseline eBGP Established), T4 (injected shutdown + prefix withdrawal caught), T5 (automated Scrapli remediation restores eBGP), and T6 (encrypted SSHv2 wire PCAP with zero cleartext leakage).

## Outro CTA (Recording Cue — Closing)
- Summarize production takeaways: combine OOB management firewalling, strict SSH host-key pinning, and structured JSON BGP auditing.
- Remind viewers to check out Udemy classes at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about.
