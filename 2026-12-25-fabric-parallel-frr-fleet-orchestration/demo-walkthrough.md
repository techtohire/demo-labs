# Recording Walkthrough — Fabric Parallel Multi-Router FRR Fleet Orchestration Lab

## Intro CTA (Required at Beginning)
> Welcome to Network Technician! Before we build and verify our parallel Fabric ThreadingGroup multi-router FRR drift-remediation and golden-backup lab live in GNS3, be sure to check out our structured hands-on networking and security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for engineering guides and career resources.

## Walkthrough Segments
1. **Topology (`gns3/topology.png`):** Show `NetAuto-Fabric` (`10.67.10.10`), `Mgmt-FRR-FW`, `Core-Mgmt-Switch`, BOTH core routers `Core-FRR-R1` (`.11`) and `Core-FRR-R2` (`.12`), and blocked `Corp-User`.
2. **Configs (`configs/fabric_fleet.py`, `configs/sshd_config`, `configs/mgmt-firewall.sh`):** Walk through `ThreadingGroup`, Ed25519 pubkey-only SSHv2, and `conn.get()` SHA-256 verification.
3. **Live 6-Check Verification (`scripts/verify.py`):** Show fleet SSH lockdown, 2/2 parallel baseline audit, simultaneous drift detection, 2/2 parallel auto-remediation, 2/2 SHA-256 SFTP archival, and encrypted parallel PCAP proof.

## Outro CTA (Required at End)
> Everything from this verified 6/6 GNS3 lab is ready for you to replicate today. Before you go, check out our hands-on networking and security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for engineering blueprints and career resources. Thanks for watching!
