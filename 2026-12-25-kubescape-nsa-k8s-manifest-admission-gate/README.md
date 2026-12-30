# Kubescape Air-Gapped NSA K8s Manifest Admission Gate

Watch the demo: [Kubescape Air-Gapped NSA K8s Manifest Admission Gate](https://www.youtube.com/watch?v=YDqHcr9NM0c)

## Overview
GNS3 Live Masterclass #197 — Kubescape Air-Gapped NSA K8s Gate

Hands-on GNS3 live lab walkthrough covering SecOps with full automated verification and wire packet capture proof.

Upstream GitHub Repository: https://github.com/kubescape/kubescape

Misconfigured Kubernetes manifests (`privileged: true`, `hostNetwork: true`, `allowPrivilegeEscalation: true`) expose cluster nodes to instant container escape. In this 4-node segmented GNS3 lab, manifests are forced through an air-gapped Kubescape v4.0.23 NSA Framework Gate that stops critical NSA controls (C-0057, C-0041, C-0016, C-0013) before workloads reach production APIs, while the edge firewall drops direct API bypasses. Verification is 6/6 PASS: direct K8s bypass DROP (8 pkts), hardened-pod 200 APPROVED, priv-pod 403 (C-0013/C-0016/C-0057), hostnet-pod 403 (C-0013/C-0016/C-0041), API ledger 1 applied / 0 risky, and the WAN PCAP (2041B) proves 0 dev / 0 risky manifests reached production.

## Contents
- `scripts/` — build_gns3_lab.py, setup_lab.py, verify.py
- `configs/` — edge-firewall.sh, kubescape_gate.py, prod_k8s_api.py
- `gns3/` — kubescape-nsa-k8s-manifest-admission-gate.gns3, kubescape-nsa-k8s-manifest-admission-gate.gns3project, topology.json, topology.png
- `demo-walkthrough.md` — step-by-step demo walkthrough
- `kubescape-nsa-k8s-manifest-admission-gate-chapters.txt` — video chapters
- `kubescape-nsa-k8s-manifest-admission-gate-youtube-description.txt` — video description source

These files accompany the video on the Network Technician channel.
