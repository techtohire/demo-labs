# Recording Walkthrough — Lynis SecOps Fleet Hardening & Score-Delta Telemetry Lab

## Intro CTA (Required at Beginning)
> Welcome to Network Technician! Before we build and verify our centralized Lynis SecOps fleet hardening audit and score-delta telemetry lab live in GNS3, be sure to check out our structured hands-on networking and security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for engineering guides and career resources.

## Walkthrough Segments
1. **Topology (`gns3/topology.png`):** Show `SOC-Compliance-Hub` (`10.65.10.10:8080`), `Edge-FRR-FW`, `DMZ-App-Host` (`172.16.65.10`), and blocked `WAN-Attacker` (`10.65.30.10`).
2. **Configs (`configs/sshd-baseline.conf` vs `configs/sshd-hardened.conf`, `configs/compliance_hub.py`, `configs/edge-firewall.sh`):** Walk through CIS SSH controls and legal banners.
3. **Live 6-Check Verification (`scripts/verify.py`):** Show WAN forged upload blocked, Phase 1 Lynis baseline findings, Phase 2 CIS hardening `hardening_index` jump & suggestion drop, centralized delta telemetry, and wire PCAP proof.

## Outro CTA (Required at End)
> Everything from this verified 6/6 GNS3 lab is ready for you to replicate today. Before you go, check out our hands-on networking and security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for engineering blueprints and career resources. Thanks for watching!
