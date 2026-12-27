# Sigma DFIR Timeline Threat Hunting & Automated C2 Containment with `Yamato-Security/hayabusa`

- **Category:** SecOps
- **Upstream Project:** [`Yamato-Security/hayabusa`](https://github.com/Yamato-Security/hayabusa) (`v4.6.0`, **3,594★**) — Blazing-fast Rust Sigma-based Windows Event Log threat hunting and DFIR timeline generator
- **GNS3 Project Name:** `ag-demo-hayabusa-sigma-dfir-timeline-threat-hunting-quarantine-lab`

## Overview & Learning Objectives

Incident responders need sub-second Sigma detection across endpoint telemetry paired with surgical network containment that stops C2 beaconing without blinding ongoing forensic log collection. **`Yamato-Security/hayabusa`** ships over **4,400 curated SigmaHQ and Hayabusa detection rules** inside a blazing-fast static Rust binary capable of hunting both `.evtx` and structured JSONL logs (`-J`) and producing machine-parseable JSONL timelines plus interactive HTML DFIR reports.

In this 6-node GNS3 SecOps lab, you will:
1. Stream live routed Sysmon JSONL telemetry from both a healthy DMZ host (`DMZ-App-Clean`) and a compromised DMZ host (`DMZ-App-Breached`) across `Edge-Firewall-FRR` to `Hayabusa-SOC-Hunter` (`:8514/ingest`).
2. Run **`hayabusa dfir-timeline -J`** across **4,412 official Hayabusa & SigmaHQ rules**, generating both a JSONL timeline (`captures/hayabusa-timeline.jsonl`) and an interactive HTML report (`captures/hayabusa-report.html`) — catching VolumeShadowCopy `mklink`, Base64 PowerShell `IEX`, and `certutil.exe` direct-IP downloads exclusively on `DMZ-App-Breached` with **0 false positives** on `DMZ-App-Clean`.
3. Trigger the authenticated `Edge-Firewall-FRR` Containment API (`:9000/block`, enforcing `401` without `X-API-Key` -> `200` with valid token).
4. Prove surgical `iptables-nft` containment: `DMZ-App-Breached -> External-C2-Drop` (`:4444`) is **100% DROPPED**, `DMZ-App-Clean` remains unaffected, and `DMZ-App-Breached -> Hayabusa-SOC-Hunter` forensic log shipping stays open!
5. Audit the live DMZ uplink PCAP confirming routed telemetry (`TCP/8514`) and C2 flows (`TCP/4444`) with zero WAN leakage.

---

## Topology & Addressing

![Topology](gns3/topology.png)

| Node | GNS3 Template | Role | Interface(s) |
| --- | --- | --- | --- |
| `Hayabusa-SOC-Hunter` | `FRR - LabForge` | `hayabusa v4.6.0` (4,412 rules) + Collector `:8514` | `eth0: 10.181.10.10/24` (gw `10.181.10.1`) |
| `Edge-Firewall-FRR` | `FRR - LabForge` | L3 Firewall (`iptables-nft`) + Auth API (`:9000`) | `eth0: .10.1`, `eth1: .20.1`, `eth2: .30.1` |
| `DMZ-Switch` | `Ethernet switch` | DMZ L2 Broadcast Segment (`10.181.20.0/24`) | `port0..2` |
| `DMZ-App-Clean` | `FRR - LabForge` | Healthy DMZ Server (benign telemetry, 0 alerts) | `eth0: 10.181.20.10/24` (gw `10.181.20.1`) |
| `DMZ-App-Breached` | `FRR - LabForge` | Compromised DMZ Server (3 attack stages + C2) | `eth0: 10.181.20.20/24` (gw `10.181.20.1`) |
| `External-C2-Drop` | `FRR - LabForge` | Simulated External C2 Listener (`TCP :4444`) | `eth0: 10.181.30.10/24` (gw `10.181.30.1`) |

---

## Prerequisites

- Local GNS3 server (`2.2.x`) on `GNS3_SERVER` (default `http://127.0.0.1:3080`)
- GNS3 templates: `FRR - LabForge` and built-in `Ethernet switch`
- Unpacked Linux static release of [`Yamato-Security/hayabusa`](https://github.com/Yamato-Security/hayabusa/releases) (`v4.6.0` musl archive containing binary, `rules/`, and `config/`), pointed to via `HAYABUSA_DIR`

---

## Replication Paths

### Option A — Import Portable GNS3 Project
1. In GNS3, select **File -> Import portable project** and pick `gns3/hayabusa-sigma-dfir-timeline-threat-hunting-quarantine-lab.gns3project`.
2. Start all 6 nodes.
3. Run `HAYABUSA_DIR=/path/to/hayabusa python3 scripts/setup_lab.py` and `python3 scripts/verify.py`.

### Option B — Build Fresh via GNS3 REST API
```bash
export GNS3_SERVER=http://127.0.0.1:3080
export HAYABUSA_DIR=/path/to/hayabusa

python3 scripts/build_gns3_lab.py
python3 scripts/setup_lab.py
python3 scripts/verify.py
```

---

## Key Files

- [`gns3/topology.json`](gns3/topology.json), [`gns3/topology.svg`](gns3/topology.svg), [`gns3/topology.png`](gns3/topology.png)
- [`gns3/hayabusa-sigma-dfir-timeline-threat-hunting-quarantine-lab.gns3project`](gns3/hayabusa-sigma-dfir-timeline-threat-hunting-quarantine-lab.gns3project) & [`gns3/hayabusa-sigma-dfir-timeline-threat-hunting-quarantine-lab.gns3`](gns3/hayabusa-sigma-dfir-timeline-threat-hunting-quarantine-lab.gns3)
- [`scripts/build_gns3_lab.py`](scripts/build_gns3_lab.py), [`scripts/setup_lab.py`](scripts/setup_lab.py), [`scripts/verify.py`](scripts/verify.py)
- [`captures/verify-output.txt`](captures/verify-output.txt), [`captures/hayabusa-timeline.jsonl`](captures/hayabusa-timeline.jsonl), [`captures/hayabusa-report.html`](captures/hayabusa-report.html), [`captures/hayabusa-dmz-uplink.pcap`](captures/hayabusa-dmz-uplink.pcap)

---

## Cleanup

Stop all nodes and close `ag-demo-hayabusa-sigma-dfir-timeline-threat-hunting-quarantine-lab` in GNS3 when done.
