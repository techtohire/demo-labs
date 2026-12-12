# NetFlow & IPFIX Anomaly Detection Lab

A self-contained, local open-source lab demonstrating how to export, collect, store, visualize, and alert on suspicious network traffic patterns using **IPFIX (RFC 7011) / NetFlow v9 (RFC 3954)** flow records.

Intended public repository path: `techtohire/demo-labs/2026-11-28-netflow-anomaly-detection-demo`

## Architecture & Components

All traffic stays inside isolated internal Docker bridge networks (`internal: true` on client and server subnets):

| Service | Container | Image / Version | Address | Role |
|---|---|---|---|---|
| `lab-router` | `nf-lab-router` | Ubuntu 24.04 + `softflowd v1.1.0` | `192.0.2.1` / `10.198.51.1` / `203.0.113.1` | Routes between client-net and server-net; exports IPFIX (`-v 10`) to `goflow2:2055` |
| `goflow2` | `nf-goflow2` | `netsampler/goflow2:v2.2.3` | `203.0.113.10:2055` | Decodes IPFIX/NetFlow v9 UDP packets to structured JSON (`/var/log/goflow2/flows.json`) |
| `promtail` | `nf-promtail` | `grafana/promtail:3.1.1` | `203.0.113.11` | Tails `flows.json` and ships flow records to Loki (`job="goflow2"`) |
| `loki` | `nf-loki` | `grafana/loki:3.1.1` | `203.0.113.12:3100` | Indexes flow logs (TSDB v13) and evaluates LogQL queries |
| `grafana` | `nf-grafana` | `grafana/grafana:11.3.0` | `203.0.113.13` (`127.0.0.1:3030`) | Light-theme web dashboard + Grafana Unified Alerting (10s evaluation) |
| `lab-client` | `nf-lab-client` | Ubuntu 24.04 (`curl`, `iperf3`) | `192.0.2.10` | Baseline HTTP traffic, `iperf3` spike, and 60 MB outbound upload |
| `lab-scanner` | `nf-lab-scanner` | Ubuntu 24.04 (`nmap`) | `192.0.2.20` | Controlled TCP SYN port scan against `lab-web` |
| `lab-web` | `nf-lab-web` | Ubuntu 24.04 (`python3`, `iperf3`) | `10.198.51.10` | Lab HTTP server (`:80`, `:443`, `:8080`, `:2222`) + `iperf3 -s` (`:5201`) |
| `lab-fileserver` | `nf-lab-fileserver` | Ubuntu 24.04 (`python3`, `iperf3`) | `10.198.51.20` | Lab HTTP upload sink (`:8000`) |

## Cost & Requirements

- **Cost:** Free — runs 100% locally using public open-source container images and local compute resources only. No cloud account or paid license is required.
- **Prerequisites:** Linux host or VM with Docker Engine and Docker Compose v2 (optional: `containerlab` for `topology.clab.yml`), ~2 GB free RAM.

## Step-by-Step Instructions

### 1. Configure Variables (Optional)

Copy `.env.example` to `.env` (or review `terraform.tfvars.example` for threshold reference values). By default, Grafana binds only to `127.0.0.1:3030` with dummy lab credentials (`admin` / `labdemo123`) and anonymous Admin access enabled for local lab convenience.

```bash
cp .env.example .env
```

### 2. Start the Stack

```bash
docker compose up -d --build
docker compose ps
```

Open Grafana (Light Theme) at `http://127.0.0.1:3030` (or your VM's private lab IP on port `3030`). The **NetFlow & IPFIX Anomaly Detection** dashboard and all three alert rules under **Alerting -> Alert rules -> NetFlow Alerts** are provisioned automatically.

### 3. Generate Baseline Normal Traffic

```bash
docker exec nf-lab-client /opt/lab/scripts/00-baseline.sh 12
```

Wait ~10 seconds for `softflowd` to export the completed flows, then inspect raw decoded IPFIX records:

```bash
docker exec nf-goflow2 tail -n 5 /var/log/goflow2/flows.json
```

Observed baseline flow (`192.0.2.10` to `10.198.51.10:80`): `bytes=395`, `packets=6`, `tcp_flags=27` (`FIN+SYN+PSH+ACK`). All three Grafana alert rules remain `Normal`.

### 4. Pattern 1 — Port Scan

```bash
docker exec nf-lab-scanner /opt/lab/scripts/01-port-scan.sh
```

- **Observed flow signature:** 120 unique destination ports from `192.0.2.20`, each `bytes=44`, `packets=1`, `tcp_flags=2` (SYN-only).
- **Alert rule:** `Port Scan Detected (Unique Destination Ports)` (`> 25` unique `dst_port` per `src_addr` in 1m).
- **Observed lifecycle:** Fires on `src_addr=192.0.2.20` (`severity=high`) while `192.0.2.10` stays `Normal`, then clears to `Normal` ~47s after the scan ends.

### 5. Pattern 2 — Short Traffic Spike

```bash
docker exec nf-lab-client /opt/lab/scripts/02-traffic-spike.sh
```

- **Observed flow signature:** 4 parallel TCP streams to `10.198.51.10:5201` (`~31.3 MB` / `~726` packets each, `100 Mbps` aggregate for 10s).
- **Alert rule:** `Traffic Spike Detected (High Byte Rate)` (`> 1,000,000` B/s over 1m).
- **Observed lifecycle:** Dashboard peaks at `2.09 MB/s`; alert fires in `7.4s` (`severity=medium`) and clears to `Normal` ~43s after the burst ends.

### 6. Pattern 3 — Unusual Large Outbound Transfer

```bash
docker exec nf-lab-client /opt/lab/scripts/03-large-transfer.sh 60
```

- **Observed flow signature:** Single outbound TCP flow `192.0.2.10 -> 10.198.51.20:8000` carrying `62,817,559` bytes (`1,912` packets) vs. `50,552` bytes return ACKs (`1,242:1` asymmetry).
- **Alert rule:** `Unusual Large Outbound Transfer Detected` (`> 20,000,000` bytes in 1m).
- **Observed lifecycle:** Dashboard reaches `62.8 MB`; alert fires in `4.1s` (`severity=critical`) and clears to `Normal` ~46.4s after completion.

### Optional Containerlab Topology

A matching Containerlab topology is provided in `topology.clab.yml` for users who prefer managing the router and host endpoints with `containerlab deploy -t topology.clab.yml` after building the local images with `docker compose build`.

## Teardown / Cleanup

To stop and remove all containers, internal lab networks, and volumes cleanly:

```bash
docker compose down -v
```

If you also deployed the optional Containerlab topology:

```bash
sudo containerlab destroy -t topology.clab.yml --cleanup
```

## Official References

- [RFC 3954 — Cisco Systems NetFlow Services Export Version 9](https://datatracker.ietf.org/doc/html/rfc3954)
- [RFC 7011 — Specification of the IP Flow Information Export (IPFIX) Protocol](https://datatracker.ietf.org/doc/html/rfc7011)
- [goflow2 (netsampler/goflow2)](https://github.com/netsampler/goflow2)
- [softflowd (irino/softflowd)](https://github.com/irino/softflowd)
- [Grafana Loki LogQL Documentation](https://grafana.com/docs/loki/latest/query/)
- [Grafana Unified Alerting Documentation](https://grafana.com/docs/grafana/latest/alerting/)

## Upstream source (vendored copy)

The software used in this demo is open source. A snapshot of its public repository (a shallow clone with the `.git` folder removed) is copied into this folder so the demo is reproducible. These are the project's own files under its own license; see each project for the current version.

| Project | Source | Commit | Copy |
|---|---|---|---|
| netsampler/goflow2 | https://github.com/netsampler/goflow2 | `32242cf0986cfab12b6152b2292e04e5104c5552` | [`upstream/goflow2/`](upstream/goflow2/) |
| irino/softflowd | https://github.com/irino/softflowd | `88df48c0f40695d9cc9c0a52081c0bb04c73905c` | [`upstream/softflowd/`](upstream/softflowd/) |

Files over 50 MB skipped for `goflow2`: none.
Files over 50 MB skipped for `softflowd`: none.
