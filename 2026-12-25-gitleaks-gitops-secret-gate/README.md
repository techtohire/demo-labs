# Gitleaks v8.30.1 Routed GitOps Pre-Receive Secret-Scanning Gate & Network-Config Leak Prevention Lab

- **Upstream GitHub Repository:** [gitleaks/gitleaks](https://github.com/gitleaks/gitleaks) (32,147★, `v8.30.1`)
- **Category:** Open-Source Security Tools
- **GNS3 Project:** `ag-demo-gitleaks-gitops-secret-gate`

## Overview
Deploy **Gitleaks v8.30.1** as a live server-side `pre-receive` GitOps secret-scanning gate across a routed GNS3 network (`DevOps-Workstation` → `Core-FRR` → `Git-Server`):
1. Audit a legacy network-automation repository with `--redact --report-format json`, catching 4 synthetic leaks (AWS key, GitHub PAT, Cisco/FRR BGP neighbor MD5 password, and SNMP RW community string).
2. Enforce server-side `pre-receive` Git hook blocking BOTH cloud secrets AND custom `.gitleaks.toml` network-config secrets over live routed SSH pushes BEFORE refs update.
3. Verify clean Vault-referenced configs pass with 0 leaks and capture live Git-over-SSH wire PCAP on `Core-FRR`!

![Topology](gns3/topology.png)

## Replication Paths
- **Option A:** Import `gns3/gitleaks-gitops-secret-gate.gns3project` in GNS3, start nodes, run `scripts/deploy_lab.py` & `scripts/verify.py`.
- **Option B:** `python3 scripts/build_gns3_lab.py && python3 scripts/deploy_lab.py && python3 scripts/verify.py`
