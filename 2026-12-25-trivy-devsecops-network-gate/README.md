# Trivy Automated DevSecOps IaC Security Gate Across a Firewalled GNS3 Network

Watch the demo: https://www.youtube.com/watch?v=IoWmq_nxIs4

## Overview

Comprehensive hands-on live DevSecOps + Network Security masterclass in GNS3 powered by Aqua Security Trivy (aquasecurity/trivy — 41,381+ stars on GitHub)! Don't rely on optional laptop security scans — enforce a true 3-zone nftables network boundary (`Dev-LAN` → `CI-SecOps` → `Prod-Deploy`) where `Trivy-Gate` is the ONLY host allowed to reach `Prod-Server:9000`, blocking insecure Terraform/Docker/K8s releases automatically and promoting only verified hardened bundles!

What You Will Master & Replicate:
• 8-node 3-zone GNS3 DevSecOps topology with Router-FW enforcing strict default-drop nftables rules
• Proving direct `Dev-Workstation -> Prod-Server` bypass is blocked at Layer 3/4
• Automated Trivy v0.77.0 `trivy config --exit-code 1` catching 11 HIGH misconfigurations (`DS-0002`, `AWS-0086..0132`, `KSV-0009..0118`) in `v1-insecure`
• Line-by-line remediation of Dockerfile, Terraform `main.tf` & Kubernetes `pod.yaml` down to 0 findings
• Automated promotion of `v1-hardened` through Router-FW Rule 20 to `Prod-Server:9000` + enterprise SBOM/Cosign hardening!

Upstream Open-Source Project:
• Aqua Security Trivy on GitHub: https://github.com/aquasecurity/trivy

## Contents

- README.md — this file
- demo-walkthrough.md
- scripts/ — build_gns3_lab.py, deploy_lab.py, trivy_gate_pipeline.py, verify.py
- configs/ — Router-FW-frr.conf, Router-FW-nftables.sh, artifact-server.py, bundles/v1-hardened/Dockerfile, bundles/v1-hardened/main.tf, bundles/v1-hardened/pod.yaml, bundles/v1-insecure/Dockerfile, bundles/v1-insecure/main.tf, bundles/v1-insecure/pod.yaml, prod-deploy-server.py
- gns3/ — startup-configs/Router-FW.cfg, topology.json, topology.png, topology.svg, trivy-devsecops-network-gate.gns3, trivy-devsecops-network-gate.gns3project

These files accompany the video on the Network Technician channel.
