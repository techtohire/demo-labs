# Suricata Routed Enterprise IDS/IPS & Zone Segmentation Lab

Hands-on GNS3 Network Security lab showcasing **[OISF/suricata](https://github.com/OISF/suricata)** (7,086★ on GitHub, actively maintained by the Open Information Security Foundation) deployed **inline** inside a multi-zone, 3-AS eBGP routed enterprise network.

Instead of running Suricata on a standalone host against static PCAP files, this lab routes live external, DMZ, and corporate traffic across **FRRouting (FRR) eBGP** and a stateful **nftables** zone firewall, demonstrating both **AF_PACKET IDS alerting** (structured EVE JSON + `fast.log`) and **inline NFQUEUE IPS active dropping** of SQL injection attacks while legitimate HTTP traffic continues uninterrupted.

## Featured Open-Source Project

- **Repository:** [https://github.com/OISF/suricata](https://github.com/OISF/suricata)
- **Stars at Discovery:** 7,086★ (actively maintained, latest commits December 2026)
- **Category:** Network Security — IDS / IPS / Network Security Monitoring (NSM)
- **Why It Matters:** Suricata is the industry-standard open-source multi-threaded network threat detection engine supporting deep HTTP/TLS/DNS protocol parsing, structured EVE JSON telemetry for SIEM ingestion, and inline Linux `NFQUEUE` intrusion prevention.

## Learning Objectives

1. Build a 3-AS eBGP routed enterprise topology (`AS 65100` WAN Edge → `AS 65150` Security Perimeter → `AS 65200` Corp Core) with route-map prefix filtering so out-of-band management never leaks into data-plane routing.
2. Enforce north-south and east-west zone segmentation with `nftables` (allowing WAN → DMZ `TCP/8080` and DMZ → Corp `TCP/8000`, while blocking direct WAN → Corp traffic).
3. Author and validate custom Suricata HTTP and TCP detection signatures (`SID 1000001–1000005`), including using `http.uri.raw` so URI normalization cannot evade path-traversal detection (`../etc/passwd`).
4. Transition Suricata from passive **AF_PACKET IDS** mode to active inline **NFQUEUE IPS** mode (`drop` rule on `queue num 0`) and prove SQL injection is blocked in real time while benign API requests still return `HTTP 200`.

## Topology & Addressing

![Suricata Routed IDS/IPS GNS3 Topology](gns3/topology.png)

| Node | GNS3 Template | Role | ASN | Interface | IP / Subnet | Notes |
| --- | --- | --- | --- | --- | --- | --- |
| `WAN-Client` | `FRR - LabForge` | External client / attacker | — | `eth0` | `198.51.100.10/24` | GW `198.51.100.1` |
| `Edge-R1` | `FRR - LabForge` | WAN Edge eBGP Router | `65100` | `lo`, `eth0`, `eth1` | `10.255.255.1/32`, `198.51.100.1/24`, `10.255.1.1/30` | Peers with `IDS-FW` |
| `IDS-FW` | `FRR - LabForge` | Zone Firewall + Suricata IDS/IPS | `65150` | `lo`, `eth0`, `eth1`, `eth2`, `eth3` | `10.255.255.2/32`, `10.255.1.2/30`, `10.255.2.1/30`, `172.16.10.1/24`, DHCP (`OOB-NAT`) | Runs `nftables` + `suricata` |
| `Core-R2` | `FRR - LabForge` | Internal Corp Distribution Router | `65200` | `lo`, `eth0`, `eth1` | `10.255.255.3/32`, `10.255.2.2/30`, `10.10.20.1/24` | Peers with `IDS-FW` |
| `DMZ-Web` | `FRR - LabForge` | DMZ Portal Web/API (`TCP/8080`) | — | `eth0` | `172.16.10.10/24` | GW `172.16.10.1` |
| `Corp-App` | `FRR - LabForge` | Internal HR/Payroll API (`TCP/8000`) | — | `eth0` | `10.10.20.10/24` | GW `10.10.20.1` |
| `OOB-NAT` | `NAT` | Out-of-band internet NAT | — | `nat0` | DHCP | Package install only |

## Prerequisites

- **GNS3 Server:** `2.2.x` running locally (default `http://127.0.0.1:3080`, override with `GNS3_SERVER`)
- **GNS3 Templates:**
  - `FRR - LabForge` (Docker image `frrouting/frr:latest`, 8 adapters)
  - `NAT` (built-in GNS3 NAT appliance)
- **Host Tools:** Python 3.8+ and Docker CLI (used by `scripts/deploy_lab.py`, `scripts/attack_replay.py`, and `scripts/verify.py`)
- **Inside `IDS-FW`:** `suricata` and `nftables` (automatically installed over `OOB-NAT` by `scripts/deploy_lab.py`)

## Replication Paths

### Option A: Import Portable GNS3 Project

1. In the GNS3 GUI, select **File → Import portable project** and choose `gns3/suricata-routed-ids-ips.gns3project`.
2. Start all nodes in the project (the FRR eBGP startup configs are persisted in the router containers).
3. Run the deployment script to start the DMZ/Corp HTTP services, apply the `nftables` zone policy, and start Suricata:

```bash
GNS3_SERVER=http://127.0.0.1:3080 python3 scripts/deploy_lab.py
```

### Option B: Build from Scratch via GNS3 REST API

```bash
# 1. Create the GNS3 project, place all 7 nodes, wire links, and start nodes
GNS3_SERVER=http://127.0.0.1:3080 python3 scripts/build_gns3_lab.py

# 2. Deploy FRR eBGP configs, host IPs/apps, nftables zone policy, and live Suricata
GNS3_SERVER=http://127.0.0.1:3080 python3 scripts/deploy_lab.py
```

## Step-by-Step Demo Commands

### 1. Replay Benign + Attack + Lateral-Movement Traffic

```bash
python3 scripts/attack_replay.py
```

Expected highlights:
- `WAN-Client → DMZ-Web /api/health` returns `200 OK` (no alert).
- `SQL Injection`, `Path Traversal (../../../../etc/passwd)`, `sqlmap User-Agent`, `DMZ → Corp /internal/payroll` exfiltration, and `WAN → Corp` direct SYN probe trigger **SIDs 1000001–1000005** in `/var/log/suricata/fast.log` and `/var/log/suricata/eve.json`.
- Direct `WAN-Client → Corp-App` TCP traffic times out because `IDS-FW` drops it at the `nftables` forward chain while Suricata still logs the ingress probe on `eth0`.

### 2. Inspect Live Suricata EVE JSON Alerts

See sample verified alerts in [`captures/suricata-fast.log`](captures/suricata-fast.log), [`captures/suricata-eve-alerts.jsonl`](captures/suricata-eve-alerts.jsonl), and packet capture [`captures/edge-to-ids-fw.pcap`](captures/edge-to-ids-fw.pcap).

> **IDS Engineering Tip:** Notice rule `SID 1000002` in `configs/suricata-local.rules` matches against `http.uri.raw` instead of `http.uri`. Suricata's `libhtp` normalizer collapses `/static/../../../../etc/passwd` to `/etc/passwd` in the normalized `http.uri` buffer — using `http.uri.raw` catches traversal sequences before normalization strips them.

### 3. Automated End-to-End Verification (IDS + Inline NFQUEUE IPS)

```bash
python3 scripts/verify.py
```

`scripts/verify.py` verifies:
1. eBGP peerings (`Edge-R1 ↔ IDS-FW ↔ Core-R2`) are `Established` and prefixes propagate cleanly.
2. Zone firewall permits `WAN → DMZ` and `DMZ → Corp`, and blocks direct `WAN → Corp`.
3. Suricata IDS alerts on all 5 custom signatures (`1000001–1000005`) in `eve.json`.
4. Suricata inline **NFQUEUE IPS** mode actively **blocks** SQL injection (`"action":"blocked"`) while benign `GET /api/health` continues returning `HTTP 200`.

Verified output from our live run is recorded in [`captures/verify-output.txt`](captures/verify-output.txt).

## Troubleshooting

- **Suricata fails to initialize on high-core hosts (`stream.memcap` error):** Keep `threads: 2` under each `af-packet` entry in `configs/suricata-lab.yaml` so Suricata does not spawn dozens of worker threads exceeding default container memory caps.
- **`iptables` legacy module errors inside Docker:** Modern Linux kernels run `nf_tables`. This lab uses native `nftables` (`configs/IDS-FW-nftables.sh`), which supports stateful tracking and `queue num 0 bypass` without legacy `iptable_filter` kernel modules.
- **OOB-NAT default route hijacking lab traffic:** `scripts/deploy_lab.py` removes the DHCP default route on `eth3` immediately after `apk add suricata nftables` so all lab subnets strictly follow eBGP.

## Cleanup

Stop all nodes and close the project via GNS3 GUI or REST API:

```bash
PROJECT_ID=$(curl -sS "${GNS3_SERVER:-http://127.0.0.1:3080}/v2/projects" \
  | python3 -c "import sys,json; print([p['project_id'] for p in json.load(sys.stdin) if p['name']=='ag-demo-suricata-routed-ids-ips'][0])")
curl -sS -X POST "${GNS3_SERVER:-http://127.0.0.1:3080}/v2/projects/${PROJECT_ID}/nodes/stop" -d '{}'
curl -sS -X POST "${GNS3_SERVER:-http://127.0.0.1:3080}/v2/projects/${PROJECT_ID}/close" -d '{}'
```
