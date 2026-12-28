# Trail of Bits Fickling AI/ML Model Supply-Chain Security Gate in a 3-Zone GNS3 Lab

- **Featured Open-Source Project:** [`trailofbits/fickling`](https://github.com/trailofbits/fickling) (**686★**, actively maintained AI/ML Python pickle decompiler & static security analyzer)
- **Category:** AI Defensive Security
- **YouTube Channel Validation:** Verified 0 prior videos on `https://www.youtube.com/@networktechnician1141`
- **GNS3 Project:** `ag-demo-fickling-ml-model-supply-chain-gate`

## Overview & Learning Objectives
Python/PyTorch `.pkl` and `.pt` checkpoints are one of the highest-risk AI supply-chain attack vectors because standard `pickle.loads()` executes arbitrary `__reduce__` code immediately upon deserialization. In this 4-node, 3-zone air-gapped GNS3 lab, you will:

1. Isolate `Model-Gate-Registry` (`172.16.87.10:8080`) behind `Edge-FRR-FW` (`iptables-nft` default-drop `FORWARD`) so `WAN-Attacker` (`10.87.30.10`) is dropped cold while only `ML-Train-Pipeline` (`10.87.10.10`) can submit models.
2. Deploy **`trailofbits/fickling`** inside `Model-Gate-Registry` to statically decompile and analyze uploaded ML checkpoints (`Pickled.load()` + `check_safety()`) **with zero code execution**.
3. Prove unauthenticated submissions return `HTTP 401` and a simulated poisoned `__reduce__` (`os.system`) ML model is rejected with **`HTTP 403 DENIED` (`LIKELY_OVERTLY_MALICIOUS`)** without ever executing its payload.
4. Prove a clean ML anomaly-detection weight checkpoint passes with **`HTTP 200 APPROVED` (`LIKELY_SAFE`) + 64-character SHA-256 attestation digest**, recorded in an immutable JSONL ledger (`captures/fickling-gate-ledger.json`) and live wire PCAP (`captures/fickling-gate.pcap`).

## Topology
![Trail of Bits Fickling AI/ML Model Security Gate Topology](gns3/topology.png)

| Node | Template | Interface | IP Address | Role |
|---|---|---|---|---|
| `ML-Train-Pipeline` | `FRR - LabForge` | `eth0` | `10.87.10.10/24` | Submits poisoned & clean ML `.pkl` artifacts |
| `Edge-FRR-FW` | `FRR - LabForge` | `eth0..eth2` | `.10.1`, `.87.1`, `.30.1` | 3-Zone `FORWARD DROP` firewall + `eth1` PCAP |
| `Model-Gate-Registry` | `FRR - LabForge` | `eth0` | `172.16.87.10/24` | `trailofbits/fickling` zero-exec admission gate (`:8080`) |
| `WAN-Attacker` | `FRR - LabForge` | `eth0` | `10.87.30.10/24` | External attacker dropped cold at L3 |

## Replication Paths
### Option A: Import Portable GNS3 Project
Import [`gns3/fickling-ml-model-supply-chain-gate.gns3project`](gns3/fickling-ml-model-supply-chain-gate.gns3project) in GNS3, start nodes, and run `python3 scripts/setup_lab.py`.

### Option B: Build from Scratch via REST API
```bash
export GNS3_SERVER="http://127.0.0.1:3080"
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py
```

## Cleanup
Stop all nodes and close `ag-demo-fickling-ml-model-supply-chain-gate` in GNS3 when finished.
