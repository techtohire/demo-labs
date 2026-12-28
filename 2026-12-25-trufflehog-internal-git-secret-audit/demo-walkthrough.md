# Demo Walkthrough — TruffleHog v3.101.0 Internal Git History Secret-Audit Lab

## Opening Reminder (Read to Viewers)
Welcome to Network Technician! Before we run TruffleHog v3.101.0 across a live three-zone routed GNS3 DevSecOps network to catch deleted private keys and database credentials hiding inside Git commit history, enforce Prod-Vault isolation at Edge-FRR-FW, and prove 100 percent remediation after scrubbing the repository, be sure to check out our structured hands-on courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for additional engineering guides and career resources.

## Step-by-Step Live Lab Cues
1. **Build & Provision:** Run `python3 scripts/build_gns3_lab.py` and `python3 scripts/setup_lab.py` to spin up `Sec-Scanner`, `Edge-FRR-FW`, `DevOps-Git-Srv`, and `Prod-Vault` with `OOB-NAT` shut down immediately after install.
2. **Phase 1 Historical Leak Audit:** Highlight how `git rm deploy_rsa.pem` in commit #2 still left the RSA private key and DB URIs exposed in commit #1 — caught instantly by `trufflehog git http://172.16.35.10:8000/corp-netops.git --json`!
3. **Phase 2 Scrubbed Re-Scan & Forensics:** Switch to the Vault-referenced clean repository, prove `phase1_leaks -> 0`, and inspect `captures/trufflehog-git-audit.pcap` and `captures/trufflehog-audit-diff.json`.

## Closing Reminder (Read to Viewers)
Thank you for watching this live GNS3 TruffleHog v3.101.0 DevSecOps Git secret-audit masterclass! Be sure to explore our hands-on networking, cloud security, and automation courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for additional engineering guides and career resources.
