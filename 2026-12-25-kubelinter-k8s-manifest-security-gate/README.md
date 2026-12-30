# StackRox KubeLinter Air-Gapped K8s Security Admission Gate

Watch the demo: [StackRox KubeLinter Air-Gapped K8s Security Admission Gate](https://www.youtube.com/watch?v=JQ6L3Pz1UX8)

## Overview
GNS3 Live Masterclass #196 — StackRox KubeLinter Air-Gapped K8s Gate

Hands-on GNS3 live lab walkthrough covering Open-Source Security Tools with full automated verification and wire packet capture proof.

Upstream GitHub Repository: https://github.com/stackrox/kube-linter

A 4-node, 3-zone GNS3 network lab enforcing forced inline Kubernetes static security linting with Red Hat StackRox KubeLinter v0.8.3 before any Deployment manifest can reach Prod-K8s-API. The KubeLinter gate blocks privileged-container, latest-tag, host-network, run-as-non-root, and no-read-only-root-fs violations, while the edge firewall drops direct API bypasses. Verification is 6/6 PASS: direct API bypass dropped, hardened deployment approved (HTTP 200), privileged/latest blocked (HTTP 403, 5 checks), hostNetwork/RW blocked (HTTP 403, 3 checks), API ledger shows 1 applied / 0 bad, and the WAN packet capture proves only hardened deployments reached the cluster.

## Contents
- `scripts/` — build_gns3_lab.py, setup_lab.py, verify.py
- `configs/` — edge-fw-iptables.sh, kubelinter_gate.py, prod_k8s_receiver.py
- `gns3/` — kubelinter-k8s-manifest-security-gate.gns3, kubelinter-k8s-manifest-security-gate.gns3project, topology.json, topology.png
- `demo-walkthrough.md` — step-by-step demo walkthrough
- `kubelinter-k8s-manifest-security-gate-chapters.txt` — video chapters
- `kubelinter-k8s-manifest-security-gate-youtube-description.txt` — video description source

These files accompany the video on the Network Technician channel.
