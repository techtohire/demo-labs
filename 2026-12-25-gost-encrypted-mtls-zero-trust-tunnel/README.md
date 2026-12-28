# go-gost v3.3.3 — Encrypted Mutual-TLS Zero-Trust Tunnel & Wire Confidentiality Lab (GNS3)

- **Upstream Repository:** [go-gost/gost](https://github.com/go-gost/gost) (`8,122★` at discovery, `v3.3.3` static Linux binary)
- **Category:** Network Security
- **GNS3 Project:** `ag-demo-gost-encrypted-mtls-zero-trust-tunnel`

## Overview & Learning Objectives
Transporting internal plaintext APIs across untrusted WAN links exposes credentials and sensitive payloads to trivial packet sniffing. **GOST v3** (`go-gost/gost`) builds high-speed, zero-dependency encrypted **mutual-TLS (`mtls`)** relay tunnels from a single static Go binary! In this live 3-zone routed GNS3 lab, you will:
1. Deploy an air-gapped private X.509 CA + **GOST v3.3.3** `relay+mtls` server (`HQ-GOST-GW:8443`) and client (`Branch-Client:8080`).
2. Prove direct plaintext bypass (`Branch-Client -> Private-App:9000`) is **BLOCKED** by `Untrusted-WAN` `iptables-nft`.
3. Verify fail-closed mTLS: missing and rogue self-signed client certificates are **REJECTED** at the TLS handshake on `HQ-GOST-GW:8443`.
4. Send 5/5 authenticated requests through the encrypted tunnel (`TOP_SECRET_PAYLOAD_GOST_MTLS_VERIFIED`), inspect EVERY raw byte of the live `Untrusted-WAN` wire PCAP proving **0 plaintext secret leaks**, and verify `Private-App` access logs!

## Topology
![Topology](gns3/topology.png)

## Two Replication Paths
- **Option A (Portable GNS3 Archive):** `File -> Import portable project` -> `gns3/gost-encrypted-mtls-zero-trust-tunnel.gns3project`
- **Option B (Automated REST API Build):**
```bash
export GNS3_SERVER=http://127.0.0.1:3080
python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py
```

## Verification & Cleanup
Run `python3 scripts/verify.py` and confirm `SUMMARY: 6/6 CHECKS PASSED`. Real outputs are written to `captures/verify-output.txt`, `captures/gost-mtls-wan-wire.pcap`, `captures/private-app-access.jsonl`, and `captures/gost-tunnel-audit.json`. Stop all nodes and close the GNS3 project when finished.
