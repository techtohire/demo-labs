# Sigstore Cosign v3.1.7 Air-Gapped Blob Signing & Verification Gate in GNS3

- **Featured Open-Source Project:** [`sigstore/cosign`](https://github.com/sigstore/cosign) (**6,567★**, `v3.1.7`, industry-standard cryptographic supply-chain signing & verification CLI)
- **Category:** Open-Source Security Tools
- **GNS3 Project:** `ag-demo-cosign-supply-chain-blob-signing-gate`

## Overview & Learning Objectives
Software supply-chain integrity depends on strict cryptographic separation between the build environment that **signs** artifacts and the production admission gate that **verifies** them. In this 4-node, 3-zone air-gapped GNS3 lab, you will:

1. Isolate `Prod-Verifier-Hub` (`172.16.85.10:8080`) behind `Edge-FRR-FW` (`iptables-nft` default-drop `FORWARD`) so `WAN-Untrusted` (`10.85.30.10`) is dropped cold while only `Build-Signer` (`10.85.10.10`) can submit signed artifacts.
2. Enforce **split-key isolation**: generate an ECDSA P-256 keypair (`cosign generate-key-pair`) and offline v0.2 signing config (`cosign signing-config create`) exclusively on `Build-Signer`, distributing **ONLY `cosign.pub`** to `Prod-Verifier-Hub`.
3. Sign `release-v2.0.0.bin` into a Sigstore JSON bundle (`cosign sign-blob --signing-config ... --bundle ...`) without any Internet dependency.
4. Prove `Prod-Verifier-Hub` rejects unauthenticated submissions (`HTTP 401`) and rejects a 1-byte tampered artifact (`HTTP 403 DENIED`, ASN.1 ECDSA signature verification failure), while approving the untampered signed release (`HTTP 200 APPROVED` + 64-char SHA-256 receipt) via `cosign verify-blob --rekor-threshold=0`.
5. Audit the append-only decision ledger (`captures/cosign-gate-ledger.json`) and live wire PCAP (`captures/cosign-gate.pcap`) proving zero WAN packets reached `eth1`.

## Topology
![Sigstore Cosign Supply-Chain Signing Gate Topology](gns3/topology.png)

| Node | Template | Interface | IP Address | Role |
|---|---|---|---|---|
| `Build-Signer` | `FRR - LabForge` | `eth0` | `10.85.10.10/24` | Holds `cosign.key` + `signing-config.json`; signs release blobs |
| `Edge-FRR-FW` | `FRR - LabForge` | `eth0..eth2` | `.10.1`, `.85.1`, `.30.1` | 3-Zone `FORWARD DROP` perimeter + `eth1` PCAP |
| `Prod-Verifier-Hub` | `FRR - LabForge` | `eth0` | `172.16.85.10/24` | Holds ONLY `cosign.pub`; runs `:8080` verification gate |
| `WAN-Untrusted` | `FRR - LabForge` | `eth0` | `10.85.30.10/24` | Blocked external attacker (`DROP` at `Edge-FRR-FW`) |

## Replication Paths
### Option A: Import Portable GNS3 Project
Import [`gns3/cosign-supply-chain-blob-signing-gate.gns3project`](gns3/cosign-supply-chain-blob-signing-gate.gns3project) in GNS3, start nodes, and run `python3 scripts/setup_lab.py`.

### Option B: Build from Scratch via REST API
```bash
export GNS3_SERVER="http://127.0.0.1:3080"
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py
```

## Verification (`scripts/verify.py`)
Runs 6 live automated tests saved to [`captures/verify-output.txt`](captures/verify-output.txt), [`captures/release-v2.0.0.bundle.json`](captures/release-v2.0.0.bundle.json), [`captures/cosign-gate-ledger.json`](captures/cosign-gate-ledger.json), and [`captures/cosign-gate.pcap`](captures/cosign-gate.pcap).

## Cleanup
Stop all nodes and close `ag-demo-cosign-supply-chain-blob-signing-gate` in GNS3 when finished.
