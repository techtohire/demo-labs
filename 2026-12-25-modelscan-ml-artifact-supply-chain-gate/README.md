# ProtectAI ModelScan Air-Gapped ML Artifact Supply-Chain Gate (GNS3 Lab)

- **Upstream Repository:** https://github.com/protectai/modelscan (`821★`, `v0.8.8`)
- **Category:** AI Defensive Security
- **Topology Diagram:** `gns3/topology.png`

## Architecture Overview
A 4-node, 3-zone GNS3 network lab enforcing **forced inline ML model serialization security scanning** with **ProtectAI ModelScan v0.8.8** (`pickle` / `PyTorch` / `Keras` / `TensorFlow` RCE protection) before any serialized model artifact can register in `Prod-ML-Registry`:

| Node | Zone | Interface / IP | Role |
|---|---|---|---|
| `ML-DataScientist` | ML Dev Zone | `eth0`: `10.106.10.10/24` | Uploads serialized `.pkl` ML model artifacts |
| `Edge-FRR-FW` | Firewall Boundary | `eth0`: `10.106.10.1`, `eth1`: `172.16.106.1`, `eth2`: `198.51.100.1` | `iptables-nft` policy drops direct `10.106.10.0/24 -> 198.51.100.0/24` bypasses |
| `ModelScan-Gate` | Air-Gapped AI Security DMZ | `eth0`: `172.16.106.10/24` (`:8080`) | Runs `ModelScan().scan()` offline without ever executing untrusted pickle opcodes |
| `Prod-ML-Registry` | Production MLOps Registry | `eth0`: `198.51.100.20/24` (`:8080`) | Registers ONLY ModelScan-approved models + records `tcpdump` proof |

## Two Replication Paths
- **Option A (Portable GNS3 Archive):** In GNS3, click **File -> Import portable project** and select `gns3/modelscan-ml-artifact-supply-chain-gate.gns3project`.
- **Option B (From Scratch via REST API):**
  ```bash
  export GNS3_SERVER=http://127.0.0.1:3080
  python3 scripts/build_gns3_lab.py
  python3 scripts/setup_lab.py
  python3 scripts/verify.py
  ```

## Verification (`scripts/verify.py`)
1. `T1_FW_BLOCKS_DIRECT_ML_REGISTRY_BYPASS`: Direct `POST` to `198.51.100.20:8080` is dropped at `Edge-FRR-FW`.
2. `T2_CLEAN_ML_WEIGHTS_APPROVED_200`: Clean serialized weight dictionary passes ModelScan (`HTTP 200`).
3. `T3_MODELSCAN_BLOCKS_OS_SYSTEM_PICKLE_RCE_403`: Blocks trojanized `.pkl` embedding `posix.system` (`HTTP 403`).
4. `T4_MODELSCAN_BLOCKS_SUBPROCESS_POPEN_RCE_403`: Blocks trojanized `.pkl` embedding `subprocess.Popen` (`HTTP 403`).
5. `T5_STATS_AND_ML_REGISTRY_ZERO_TROJAN_MODELS`: Proves 1 clean model registered and 0 trojanized models stored.
6. `T6_WIRE_PCAP_CLEAN_MODELS_ONLY`: WAN packet capture proves zero direct bypass traffic and zero trojanized bytes on the registry wire.
