# Recording Walkthrough — Paramiko SSHv2 Router Drift Audit & SFTP Backup Lab

## Intro CTA (Required at Beginning)
> Welcome to Network Technician! Before we build and verify our hardened Paramiko SSHv2 router drift-detection, auto-remediation, and SFTP golden backup lab live in GNS3, be sure to check out our structured hands-on networking and security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for engineering guides and career resources.

## Walkthrough Segments
1. **Topology (`gns3/topology.png`):** Show `NetAuto-Controller` (`10.63.10.10`), `Mgmt-FRR-FW`, `Core-FRR-R1` (`172.16.63.10`, `lo 10.255.63.1/32`), and blocked `Corp-User` (`10.63.30.10`).
2. **Configs (`configs/paramiko_remediate.py`, `configs/sshd_config`, `configs/mgmt-firewall.sh`):** Highlight `RejectPolicy()`, Ed25519-only auth (`PasswordAuthentication no`), and `open_sftp()` SHA-256 verification.
3. **Live 6-Check Verification (`scripts/verify.py`):** Show `Corp-User` blocked on `:22`, unpinned host-key rejection, live blackhole route drift detection, automated remediation, SFTP golden backup SHA-256 match, and encrypted `:22` PCAP proof.

## Outro CTA (Required at End)
> Everything from this verified 6/6 GNS3 lab is ready for you to replicate today. Before you go, check out our hands-on courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for engineering blueprints and career resources. Thanks for watching!
