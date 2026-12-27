# Zero-CA eBPF TLS Plaintext Inspection & Automated Exfiltration Containment with `gojue/ecapture`

- **Category:** Network Security
- **Upstream Project:** [`gojue/ecapture`](https://github.com/gojue/ecapture) (`v2.12.2`, **15,681★**) — Capture SSL/TLS plaintext with eBPF uprobes on Linux/Android with zero MITM proxy or custom CA installation
- **GNS3 Project Name:** `ag-demo-ecapture-ebpf-tls-plaintext-exfil-inspection-lab`

## Overview & Learning Objectives

Traditional TLS inspection requires deploying inline MITM proxies and pushing custom root CAs onto every container — breaking certificate-pinned clients and introducing latency and key-management risk. **`gojue/ecapture`** flips the paradigm by attaching **eBPF uprobes** directly to OpenSSL (`libssl.so.3`), Go TLS, or GnuTLS functions inside the Linux kernel, reading plaintext immediately before encryption and after decryption while keeping end-to-end TLS 1.3 wire encryption 100% untouched.

In this 4-node segmented GNS3 Network Security lab, you will:
1. Run **`gojue/ecapture v2.12.2`** inside an Ubuntu 24.04 workload (`App-Client-eCapture`) attaching live eBPF uprobes to `/usr/lib/x86_64-linux-gnu/libssl.so.3` with zero MITM proxy and zero custom CA.
2. Transmit real end-to-end HTTPS (TLS) requests across `Edge-Firewall-FRR` to both `Trusted-TLS-API` (`:443`) and an unauthorized `Rogue-TLS-C2` (`:443`) carrying a secret DLP marker (`EXFIL_TOKEN_9842_CUSTOMER_LEDGER`).
3. Verify `captures/ecapture-decrypted-tls.log` captures the exact plaintext `POST /exfil` request and secret marker straight from OpenSSL memory, while `captures/ecapture-tls-wire.pcap` proves the secret is **100% invisible (encrypted)** on the wire!
4. Trigger the authenticated `Edge-Firewall-FRR` Policy API (`:9000/block`, enforcing `401` without `X-API-Key` -> `200` with token) to drop `Rogue-TLS-C2` via `iptables-nft` while keeping `Trusted-TLS-API` returning `200 OK`.

---

## Topology & Addressing

![Topology](gns3/topology.png)

| Node | GNS3 Template | Role | Interface(s) |
| --- | --- | --- | --- |
| `App-Client-eCapture` | `BIRD - LabForge` | Ubuntu 24.04 + `gojue/ecapture v2.12.2` eBPF `libssl.so.3` sensor | `eth0: 10.182.10.10/24` (gw `10.182.10.1`) |
| `Edge-Firewall-FRR` | `FRR - LabForge` | L3 Firewall (`iptables-nft`) + Auth Policy API (`:9000`) | `eth0: .10.1`, `eth1: .20.1`, `eth2: .30.1` |
| `Trusted-TLS-API` | `FRR - LabForge` | Authorized Internal HTTPS Server (`:443 TLS`) | `eth0: 10.182.20.10/24` (gw `10.182.20.1`) |
| `Rogue-TLS-C2` | `FRR - LabForge` | Unauthorized External HTTPS Exfil Drop (`:443 TLS`) | `eth0: 10.182.30.10/24` (gw `10.182.30.1`) |

---

## Prerequisites

- Local GNS3 server (`2.2.x`) on `GNS3_SERVER` (default `http://127.0.0.1:3080`) on Linux kernel `>= 4.18` with eBPF CO-RE support
- GNS3 templates: `FRR - LabForge` and `BIRD - LabForge`
- Linux binary `ecapture` (`v2.12.2`) from [`gojue/ecapture` releases](https://github.com/gojue/ecapture/releases), passed via `ECAPTURE_BIN`

---

## Replication Paths

### Option A — Import Portable GNS3 Project
1. In GNS3, select **File -> Import portable project** and pick `gns3/ecapture-ebpf-tls-plaintext-exfil-inspection-lab.gns3project`.
2. Start all 4 nodes.
3. Run `ECAPTURE_BIN=/path/to/ecapture python3 scripts/setup_lab.py` and `python3 scripts/verify.py`.

### Option B — Build Fresh via GNS3 REST API
```bash
export GNS3_SERVER=http://127.0.0.1:3080
export ECAPTURE_BIN=/path/to/ecapture

python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py
```

---

## Key Files

- [`gns3/topology.json`](gns3/topology.json), [`gns3/topology.svg`](gns3/topology.svg), [`gns3/topology.png`](gns3/topology.png)
- [`gns3/ecapture-ebpf-tls-plaintext-exfil-inspection-lab.gns3project`](gns3/ecapture-ebpf-tls-plaintext-exfil-inspection-lab.gns3project) & [`gns3/ecapture-ebpf-tls-plaintext-exfil-inspection-lab.gns3`](gns3/ecapture-ebpf-tls-plaintext-exfil-inspection-lab.gns3)
- [`configs/ecapture-dlp.sh`](configs/ecapture-dlp.sh)
- [`scripts/build_gns3_lab.py`](scripts/build_gns3_lab.py), [`scripts/setup_lab.py`](scripts/setup_lab.py), [`scripts/verify.py`](scripts/verify.py)
- [`captures/verify-output.txt`](captures/verify-output.txt), [`captures/ecapture-decrypted-tls.log`](captures/ecapture-decrypted-tls.log), [`captures/ecapture-tls-wire.pcap`](captures/ecapture-tls-wire.pcap)

---

## Cleanup

Stop all nodes and close `ag-demo-ecapture-ebpf-tls-plaintext-exfil-inspection-lab` in GNS3 when finished.
