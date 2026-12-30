# yannh/kubeconform Air-Gapped Kubernetes GitOps Schema Admission Gate

Watch the demo: https://www.youtube.com/watch?v=k77n0NhTLRg

## Overview

Hands-on GNS3 live lab walkthrough covering Network Automation with full automated verification and wire packet capture proof. Silent typos in Kubernetes NetworkPolicy YAML (such as a misspelled egress rules field) can silently leave pods wide open if not caught before kubectl apply. In this 4-node, 3-zone GNS3 lab, Edge-FRR-FW blocks direct GitOps pushes from GitOps-CI-Runner to Prod-Cluster-API and forces every manifest through an air-gapped Kubeconform-Gate running yannh/kubeconform v0.8.0 in -strict mode, backed by a pre-warmed offline JSON schema cache. Verification proves the direct bypass is dropped, a NetworkPolicy typo and an invalid Service port type are denied (HTTP 403), and a valid 2-resource bundle is admitted (200) with a cluster audit.

## Contents

- `configs/` — bad-strict-netpol.yaml, bad-type-service.yaml, edge-iptables.sh, kubeconform-gate.py, prod-cluster-api.py, valid-netpol-svc.yaml
- `gns3/` — kubeconform-k8s-gitops-schema-admission-gate.gns3, kubeconform-k8s-gitops-schema-admission-gate.gns3project, topology.json, topology.png, topology.svg
- `scripts/` — build_gns3_lab.py, setup_lab.py, verify.py
- `demo-walkthrough.md`
- `kubeconform-k8s-gitops-schema-admission-gate-chapters.txt`
- `kubeconform-k8s-gitops-schema-admission-gate-youtube-description.txt`

These files accompany the video on the Network Technician channel.
