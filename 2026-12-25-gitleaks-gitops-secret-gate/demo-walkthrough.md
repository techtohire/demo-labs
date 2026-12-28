# Demo Walkthrough — Gitleaks v8.30.1 Routed GitOps Secret-Scanning Gate

## Opening CTA
Welcome to Network Technician! Before we block leaked cloud credentials and hardcoded BGP passwords in real time over routed Git-over-SSH using Gitleaks v8.30.1 inside GNS3, check out our hands-on courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for additional engineering guides and career resources.

## Walkthrough Highlights
1. Present 3-node routed GitOps topology (`gns3/topology.png`).
2. Inspect `configs/gitleaks.toml` (extending default rules with custom `netops-bgp-neighbor-password` and `netops-snmp-rw-community` rules) and `configs/pre-receive`.
3. Run `scripts/verify.py` proving historical 4-secret JSON audit, live SSH push rejection of AWS key & BGP password, clean Vault-safe push acceptance, and wire PCAP.

## Closing CTA
Replicate everything using `gns3/gitleaks-gitops-secret-gate.gns3project` or `scripts/build_gns3_lab.py`. Explore our Udemy courses at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about!
