# TruffleHog v3.101.0 — Routed DevSecOps Internal Git History Secret-Audit Lab (GNS3)

- **Upstream Repository:** [trufflesecurity/trufflehog](https://github.com/trufflesecurity/trufflehog) (`30,347★` at discovery, `v3.101.0` static Linux binary)
- **Category:** Open-Source Security Tools
- **GNS3 Project:** `ag-demo-trufflehog-internal-git-secret-audit`

## Overview & Learning Objectives
Deleting an accidentally committed private key or database URI in a follow-up Git commit does **NOT** remove it — the secret stays embedded in Git history forever! **TruffleHog** (`trufflesecurity/trufflehog`, 30,347★) scans full Git commit history across 800+ credential detectors. In this 3-zone routed GNS3 DevSecOps lab, you will:
1. Deploy an air-gapped **TruffleHog v3.101.0** scanner (`10.35.30.10`, `OOB-NAT eth1=down`).
2. Verify `Edge-FRR-FW` perimeter isolation blocking direct `Sec-Scanner -> Prod-Vault:9000`.
3. Run a **Phase 1 live routed Git audit** (`trufflehog git http://172.16.35.10:8000/corp-netops.git --json`) catching a deleted RSA private key and database URIs buried in earlier Git history!
4. Deploy a **Phase 2 scrubbed repository** with Vault environment references and `.gitignore`, re-scan to prove **0 secrets found (100% remediation)**, and archive the wire PCAP + remediation diff JSON!

## Topology
![Topology](gns3/topology.png)

## Two Replication Paths
- **Option A (Portable GNS3 Archive):** `File -> Import portable project` -> `gns3/trufflehog-internal-git-secret-audit.gns3project`
- **Option B (Automated REST API Build):**
```bash
export GNS3_SERVER=http://127.0.0.1:3080
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py
```

## Verification & Cleanup
Run `python3 scripts/verify.py` and confirm `SUMMARY: 6/6 CHECKS PASSED`. Real outputs are written to `captures/verify-output.txt`, `captures/trufflehog-phase1-leaks.json`, `captures/trufflehog-phase2-clean.json`, `captures/trufflehog-audit-diff.json`, and `captures/trufflehog-git-audit.pcap`. Stop all nodes and close the GNS3 project when finished.
