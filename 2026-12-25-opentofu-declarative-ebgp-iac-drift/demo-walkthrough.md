# Recording-Ready Demo Walkthrough: OpenTofu v1.13.13 Declarative eBGP IaC & Drift Remediation

## Intro & Viewer Resources
- **On screen:** Show `gns3/topology.png` and `https://github.com/opentofu/opentofu` (`31,345★`).
- **Narration cue:**
  > Welcome! Before we build this live Infrastructure-as-Code eBGP automation lab in GNS3 with OpenTofu v1.13.13, be sure to check out our complete networking, cloud, and security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for additional engineering guides.
  > Today we are using OpenTofu declaratively to converge a real FRR eBGP peering (`AS 65301 ↔ AS 65302`), verify loopback routing, inject unauthorized manual CLI drift via `vtysh`, and self-heal our router cleanly with `tofu apply -replace`!

## Live Verification (`python3 scripts/verify.py`)
1. `OpenTofu v1.13.13` validates HCL cleanly (`valid=True`), OOB-NAT `DOWN`.
2. `tofu apply -auto-approve` provisions both `FRR-Router-A` and `FRR-Router-B` (`2 added`) and writes `terraform.tfstate`.
3. Live eBGP reaches `Established` (`pfxRcd=1`) and Loopback ping (`10.30.101.1 -> 10.30.102.1`) passes with `0% packet loss`.
4. Unauthorized manual CLI drift (`neighbor shutdown` + `ROGUE-MANUAL-DRIFT`) breaks peering & is caught by state audit.
5. `tofu apply -replace` self-heals `FRR-Router-A`, restoring eBGP `Established` & `0% loss` ping + wire PCAP saved to `captures/opentofu-ebgp-mgmt.pcap`.

## Outro & Viewer Resources
- **Narration cue:**
  > Six out of six live OpenTofu Network Automation checks verified in GNS3! Explore our complete Udemy courses at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for more hands-on labs. Thanks for watching!
