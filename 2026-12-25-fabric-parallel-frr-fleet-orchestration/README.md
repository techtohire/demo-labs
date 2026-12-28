# Fabric Parallel Multi-Router FRR Fleet Orchestration & Golden Archive Lab (GNS3)

- **Upstream Repository:** [fabric/fabric](https://github.com/fabric/fabric) (**15,542★** at discovery, `v3.2.3`)
- **Category:** Network Automation
- **GNS3 Project:** `ag-demo-fabric-parallel-frr-fleet-orchestration`

## Overview & Learning Objectives
**Fabric** is Python's high-level SSHv2 parallel fleet orchestration library (`ThreadingGroup`, `Connection.get()`). In this 5-node air-gapped GNS3 lab, you will orchestrate TWO live FRR core routers (`Core-FRR-R1` `.11` and `Core-FRR-R2` `.12`) simultaneously behind `Mgmt-FRR-FW`:
1. Block `Corp-User` SSH `:22` probes to the entire router fleet (`172.16.67.0/24`) while permitting strictly `NetAuto-Fabric` over Ed25519 pubkey-only SSHv2.
2. Audit BOTH routers concurrently via `ThreadingGroup.run()`, detect simultaneous rogue blackhole route drift (`203.0.113.0/24`), and remediate 2/2 routers in parallel back to `COMPLIANT`.
3. Archive verified golden running configs from both routers via `conn.get()` with 2/2 SHA-256 matches and inspect encrypted parallel SSHv2 wire PCAP!

## Topology Diagram
![Fabric Parallel Fleet Topology](gns3/topology.png)

## Replication Paths
### Option A — Import Portable GNS3 Project
Import `gns3/fabric-parallel-frr-fleet-orchestration.gns3project`, start nodes, and run `python3 scripts/setup_lab.py` + `python3 scripts/verify.py`.

### Option B — Build From Scratch via GNS3 REST API
```bash
export GNS3_SERVER=http://127.0.0.1:3080
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py
```

## Cleanup
Stop all nodes and close `ag-demo-fabric-parallel-frr-fleet-orchestration` in GNS3 when finished.
