# ControlPlane Kubesec v2.15.0 Quantitative Risk-Scoring K8s Admission Gate (GNS3 Lab)

- **Upstream Repository:** https://github.com/controlplaneio/kubesec (`1,493★`, `v2.15.0`)
- **Category:** SecOps
- **Topology Diagram:** `gns3/topology.png`

## Architecture Overview
A 4-node, 3-zone GNS3 network lab enforcing **quantitative Kubernetes risk scoring** (`score >= +5` and zero critical findings) with **`controlplaneio/kubesec v2.15.0`** air-gapped before any Pod manifest reaches `Prod-K8s-API`:

| Node | Zone | Interface / IP | Role |
|---|---|---|---|
| `DevSecOps-Client` | DevSecOps Zone | `eth0`: `10.111.10.10/24` | Submits Pod YAML manifests |
| `Edge-FRR-FW` | Firewall Boundary | `eth0`: `10.111.10.1`, `eth1`: `172.16.111.1`, `eth2`: `198.51.100.1` | Drops direct `10.111.10.0/24 -> 198.51.100.0/24` API bypasses |
| `Kubesec-Risk-Gate` | Air-Gapped Risk DMZ | `eth0`: `172.16.111.10/24` (`:8080`) | Runs `kubesec scan <file>` offline enforcing `score >= +5` & zero critical rules |
| `Prod-K8s-API` | Production API | `eth0`: `198.51.100.20/24` (`:8080`) | Accepts ONLY high-score hardened pods + records `tcpdump` proof |

## Two Replication Paths
- **Option A (Portable GNS3 Archive):** In GNS3, click **File -> Import portable project** and select `gns3/kubesec-risk-scoring-admission-gate.gns3project`.
- **Option B (From Scratch via REST API):**
  ```bash
  export GNS3_SERVER=http://127.0.0.1:3080
  python3 scripts/build_gns3_lab.py
  python3 scripts/setup_lab.py
  python3 scripts/verify.py
  ```

## Verification (`scripts/verify.py`)
1. `T1_FW_BLOCKS_DIRECT_API_BYPASS`: Direct `POST` to `198.51.100.20:8080` is dropped at `Edge-FRR-FW`.
2. `T2_HIGH_SCORE_HARDENED_POD_APPROVED_200`: Hardened Pod scoring `>= +5` passes (`HTTP 200`).
3. `T3_KUBESEC_BLOCKS_NEGATIVE_SCORE_CRITICAL_POD_403`: Blocks privileged/`SYS_ADMIN`/`hostNetwork`/`hostPID` Pod with negative risk score (`HTTP 403`).
4. `T4_KUBESEC_BLOCKS_UNDERHARDENED_LOW_SCORE_403`: Blocks bare unhardened Pod scoring below `+5` (`HTTP 403`).
5. `T5_STATS_AND_API_LEDGER_HIGH_SCORE_ONLY`: Confirms 1 high-score pod applied and 0 risky/low-score pods stored.
6. `T6_WIRE_PCAP_HARDENED_HIGH_SCORE_ONLY`: WAN packet capture proves zero direct bypass traffic and zero rejected YAML bytes on the cluster wire.
