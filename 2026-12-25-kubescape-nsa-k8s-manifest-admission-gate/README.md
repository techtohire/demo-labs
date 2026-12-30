# Kubescape v4.0.23 — Air-Gapped NSA Framework Kubernetes Manifest Admission Gate in GNS3

- **Featured Open-Source Project:** [kubescape/kubescape](https://github.com/kubescape/kubescape) (`v4.0.23`, **12,080★**)
- **Category:** Security Operations (SecOps)
- **Why It Matters:** Misconfigured Kubernetes manifests (`privileged: true`, `hostNetwork: true`, `allowPrivilegeEscalation: true`) expose cluster nodes to instant container escape. Forcing manifests through an air-gapped **Kubescape v4.0.23 NSA Framework Gate** stops critical NSA controls (`C-0057`, `C-0041`, `C-0016`) before workloads reach production APIs.

## Topology Diagram
![Kubescape NSA Admission Gate Topology](gns3/topology.png)

## Replication Paths
- **Option A (Portable Archive):** Import `gns3/kubescape-nsa-k8s-manifest-admission-gate.gns3project` in GNS3.
- **Option B (Automated API Build):**
  ```bash
  export GNS3_SERVER="http://127.0.0.1:3080"
  python3 scripts/build_gns3_lab.py
  python3 scripts/setup_lab.py
  python3 scripts/verify.py
  ```
