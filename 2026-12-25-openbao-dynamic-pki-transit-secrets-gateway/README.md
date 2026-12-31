# OpenBao Dynamic X.509 PKI & Transit Encryption Secrets Gateway

Watch the demo: https://www.youtube.com/watch?v=FdoV5B0jFcc

## Overview

Eliminating static long-lived TLS certificates and plaintext credentials requires centralized dynamic secrets management behind strict perimeter controls. In this 4-node, 3-zone GNS3 lab, OpenBao-Secrets-GW (openbao/openbao v2.7.4) sits in an isolated DMZ behind Edge-FRR-FW blocking all WAN probes while serving App-Workload with short-lived dynamic X.509 certificates (pki/issue/netops-role), Transit Encryption-as-a-Service (transit/encrypt/netops-bgp-key), and least-privilege HCL policies denying access to admin secrets (HTTP 403). Hands-on GNS3 live lab walkthrough covering Network Security with full automated verification and wire packet capture proof.

## Contents

- `scripts/` — build_gns3_lab.py, setup_lab.py, verify.py
- `configs/` — bootstrap-openbao.sh, cisco-edge-r1.cfg, edge-iptables.sh, netops-app-policy.hcl
- `gns3/` — openbao-dynamic-pki-transit-secrets-gateway.gns3, openbao-dynamic-pki-transit-secrets-gateway.gns3project, topology.json, topology.png, topology.svg
- `demo-walkthrough.md`
- `openbao-dynamic-pki-transit-secrets-gateway-chapters.txt`
- `openbao-dynamic-pki-transit-secrets-gateway-youtube-description.txt`

These files accompany the video on the Network Technician channel.
