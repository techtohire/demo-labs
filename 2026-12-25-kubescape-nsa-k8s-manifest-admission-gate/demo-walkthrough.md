# Kubescape v4.0.23 Air-Gapped NSA K8s Admission Gate — Recording Walkthrough

## Opening CTA
Welcome! Before diving into this live Kubescape v4.0.23 air-gapped NSA Kubernetes admission gate lab in GNS3, explore our comprehensive networking, cloud, and security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for engineering guides and career mentorship.

## Demo Walkthrough Steps
1. Explain the 4-node, 3-zone forced K8s admission topology (`DevOps-Deployer -> Edge-FRR-FW -> Kubescape-Gate -> Prod-K8s-API`).
2. Prove `Edge-FRR-FW` blocks direct API bypass from `DevOps-Deployer` to `Prod-K8s-API` (T1).
3. Submit a hardened non-root read-only Pod manifest and verify HTTP 200 acceptance (T2).
4. Submit manifests violating NSA controls (`privileged: true` -> `C-0057`, `hostNetwork: true` -> `C-0041`) — watch air-gapped Kubescape block both with HTTP 403 (T3–T4).
5. Audit gateway stats, applied manifest ledger, and WAN wire PCAP proving zero risky manifests reached production (T5–T6).

## Closing CTA
Thanks for watching! Check out all our full-length networking and security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for more hands-on labs.
