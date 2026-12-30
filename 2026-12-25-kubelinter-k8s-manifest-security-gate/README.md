# StackRox KubeLinter v0.8.3 Air-Gapped K8s Security Admission Gate (GNS3 Lab)

- **Upstream Repository:** https://github.com/stackrox/kube-linter (`3,542★`, `v0.8.3`)
- **Category:** Open-Source Security Tools
- **Topology Diagram:** `gns3/topology.png`

## Architecture Overview
A 4-node, 3-zone GNS3 network lab enforcing **forced inline Kubernetes static security linting** with **Red Hat StackRox KubeLinter v0.8.3** before any Deployment manifest can reach `Prod-K8s-API`:

| Node | Zone | Interface / IP | Role |
|---|---|---|---|
| `GitOps-Pusher` | GitOps Dev | `eth0`: `10.109.10.10/24` | Submits Kubernetes Deployment YAML manifests |
| `Edge-FRR-FW` | Firewall Boundary | `eth0`: `10.109.10.1`, `eth1`: `172.16.109.1`, `eth2`: `198.51.100.1` | Drops direct `10.109.10.0/24 -> 198.51.100.0/24` API bypasses |
| `KubeLinter-Gate` | Air-Gapped Linter DMZ | `eth0`: `172.16.109.10/24` (`:8080`) | Runs `kube-linter lint --format json` offline blocking `privileged-container`, `latest-tag`, `host-network`, `run-as-non-root`, `no-read-only-root-fs` |
| `Prod-K8s-API` | Prod Cluster API | `eth0`: `198.51.100.20/24` (`:8080`) | Accepts ONLY KubeLinter-approved deployments + records `tcpdump` proof |

## Two Replication Paths
- **Option A (Portable GNS3 Archive):** In GNS3, click **File -> Import portable project** and select `gns3/kubelinter-k8s-manifest-security-gate.gns3project`.
- **Option B (From Scratch via REST API):**
  ```bash
  export GNS3_SERVER=http://127.0.0.1:3080
  python3 scripts/build_gns3_lab.py
  python3 scripts/setup_lab.py
  python3 scripts/verify.py
  ```

## Verification (`scripts/verify.py`)
1. `T1_FW_BLOCKS_DIRECT_API_BYPASS`: Direct `POST` to `198.51.100.20:8080` is dropped at `Edge-FRR-FW`.
2. `T2_HARDENED_DEPLOY_APPROVED_200`: Hardened non-root read-only Deployment passes KubeLinter (`HTTP 200`).
3. `T3_KUBELINTER_BLOCKS_PRIVILEGED_AND_LATEST_403`: Blocks `privileged: true` + `nginx:latest` (`HTTP 403`).
4. `T4_KUBELINTER_BLOCKS_HOSTNET_AND_RW_ROOTFS_403`: Blocks `hostNetwork: true` + writable rootFS (`HTTP 403`).
5. `T5_STATS_AND_API_LEDGER_ZERO_INSECURE_DEPLOYS`: Confirms 1 hardened deployment applied and 0 insecure manifests stored.
6. `T6_WIRE_PCAP_HARDENED_DEPLOYS_ONLY`: WAN packet capture proves zero direct bypass traffic and zero rejected YAML bytes on the cluster link.
