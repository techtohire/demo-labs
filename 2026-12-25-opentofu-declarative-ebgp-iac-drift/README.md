# OpenTofu v1.13.13 Declarative eBGP Fabric Provisioning & Live Drift Remediation (GNS3 Lab)

**Category:** Network Automation  
**Upstream Repository:** [opentofu/opentofu](https://github.com/opentofu/opentofu) (`31,345★` at discovery • release `v1.13.13`)  
**GNS3 Project Name:** `ag-demo-opentofu-declarative-ebgp-iac-drift`

## Overview & Why OpenTofu Is Trending
[OpenTofu](https://github.com/opentofu/opentofu) (`31,345★`, Linux Foundation CNCF-backed open-source Terraform fork) is the community-driven standard for declarative Infrastructure-as-Code. In this hands-on GNS3 Network Automation lab, you run **OpenTofu v1.13.13** 100% air-gapped using built-in `terraform_data` to declaratively configure a real live **FRR eBGP peering (`AS 65301 ↔ AS 65302`)**, prove **0% packet loss Loopback-to-Loopback routing**, inject manual CLI drift via `vtysh`, detect drift via state audit, and self-heal declaratively via `tofu apply -replace`!

## Topology Diagram
![OpenTofu Declarative eBGP GNS3 Topology](gns3/topology.png)

## Two Ways to Replicate

### Option A: Import Portable GNS3 Project
Import `gns3/opentofu-declarative-ebgp-iac-drift.gns3project`, start all nodes, and run `python3 scripts/setup_lab.py`.

### Option B: Build From Scratch via GNS3 REST API
```bash
export GNS3_SERVER="http://127.0.0.1:3080"
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py | tee captures/verify-output.txt
```
Expected summary: `SUMMARY: 6/6 CHECKS PASSED`.  
When done, stop all nodes and close `ag-demo-opentofu-declarative-ebgp-iac-drift` in GNS3.
