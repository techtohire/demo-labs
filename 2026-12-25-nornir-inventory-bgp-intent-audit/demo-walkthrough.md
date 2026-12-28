# Demo Walkthrough: Nornir 3.7.0 Inventory-Driven Spine/Leaf BGP Intent Audit

## Intro & Course Resources
Welcome to this hands-on GNS3 network automation walkthrough! Before we reconcile live Spine and Leaf FRR routers straight from Nornir YAML inventory, be sure to check out our full Udemy courses at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for engineering guides and career resources.

## 1. Architecture & YAML Source of Truth
- Walk through `gns3/topology.png` (`Nornir-Controller` -> `Mgmt-FRR-FW` -> `Core-Mgmt-Switch` -> `Spine-FRR-1` & `Leaf-FRR-1`, plus blocked `Corp-User`).
- Show `configs/hosts.yaml` and `configs/groups.yaml` modeling per-role intent (`expected_lo`, `expected_asn`, `forbidden_route`).

## 2. Live Provisioning & 6-Test Intent Verification
```bash
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py
```
- Highlight all 6 passing checks: `Corp-User` SSH `:22` blocked, Nornir `F(groups__contains="spine")` scoping, multi-role drift caught (`forbidden_route` on Spine + `missing_loopback` on Leaf), threaded concurrent auto-remediation back to `2/2 COMPLIANT`, SHA-256 golden backups, and encrypted TCP/22 wire PCAP (`cleartext_leak=False`).

## Outro & Next Steps
You now have a complete, repeatable GNS3 blueprint for pure-Python Nornir intent-driven network automation. Check out our Udemy courses at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about to keep leveling up your automation and security skills.
