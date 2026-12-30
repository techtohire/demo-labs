# yannh/kubeconform Air-Gapped Kubernetes GitOps Schema Admission Gate

- **Upstream GitHub Repo:** https://github.com/yannh/kubeconform (`v0.8.0`, **3,296★** at discovery)
- **Category:** Network Automation
- **GNS3 Project:** `ag-demo-kubeconform-k8s-gitops-schema-admission-gate`

## Overview & Learning Objectives
Silent typos in Kubernetes `NetworkPolicy` YAML (such as misspelled `egressRulesTypo`) can silently leave pods wide open if not caught before `kubectl apply`. In this 4-node, 3-zone GNS3 lab, **Edge-FRR-FW** blocks direct GitOps pushes from `GitOps-CI-Runner` to `Prod-Cluster-API` and forces every manifest through an air-gapped **Kubeconform-Gate** running `yannh/kubeconform v0.8.0` in `-strict` mode backed by a pre-warmed offline JSON schema cache.

## Topology Diagram
![Topology Diagram](gns3/topology.png)

| Node | Template | Zone | Interfaces | Role |
|---|---|---|---|---|
| `GitOps-CI-Runner` | `FRR-Docker (frrouting/frr:latest)` | GitOps LAN | `eth0: 10.125.10.10/24` | Submits 3 K8s YAML bundles & tests direct bypass |
| `Edge-FRR-FW` | `FRR-Docker (frrouting/frr:latest)` | 3-Zone Edge FW | `eth0: 10.125.10.1/24`, `eth1: 172.16.125.1/24`, `eth2: 172.16.126.1/24` | Enforces 3-zone iptables-nft policy & captures Prod PCAP |
| `Kubeconform-Gate` | `FRR-Docker (frrouting/frr:latest)` | DMZ Schema Gate | `eth0: 172.16.125.10/24` | Air-gapped `kubeconform v0.8.0 -strict` API (`:8080`) |
| `Prod-Cluster-API` | `FRR-Docker (frrouting/frr:latest)` | Prod Cluster Zone | `eth0: 172.16.126.20/24` | Production K8s API endpoint (`:9090`) accepting validated YAML |

## Replication Paths
```bash
export GNS3_SERVER=http://127.0.0.1:3080
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py
```
Or import `gns3/kubeconform-k8s-gitops-schema-admission-gate.gns3project` via **File → Import portable project** in GNS3.

## Cleanup
Stop all nodes and close `ag-demo-kubeconform-k8s-gitops-schema-admission-gate` in GNS3.
