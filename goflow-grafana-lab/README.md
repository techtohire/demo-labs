# GoFlow2 + Grafana Live Flow Telemetry Lab

A self-contained, reproducible Docker Compose networking lab that proves real network flow telemetry works end-to-end: routed traffic flows across two OSPF routers, `softflowd` exports live IPFIX records to a GoFlow2 collector, a lightweight metrics bridge feeds Prometheus, and a provisioned Grafana dashboard renders live flow metrics backed by real records.

## What This Lab Proves

1. **Collector operational (`goflow2`)**: `netsampler/goflow2:v2.2.7` starts cleanly, listens on UDP `4739` (NetFlow/IPFIX) and UDP `6343` (sFlow), serves Prometheus metrics on `:8080/metrics`, and writes JSONL flow records to `/var/lib/goflow/flows.jsonl`.
2. **Router exporter configured (`r1`)**: `softflowd` runs on router `r1` using `/etc/softflowd/softflowd.conf`, bound dynamically to `r1`'s transit interface (`10.200.12.1`) and exporting IPFIX (`-v 10`) at 1-in-1 lab sampling to `10.200.10.10:4739`.
3. **Real flows arrive (Centerpiece Proof 1)**: Generating real ICMP and 384 KB TCP (`dst_port=8081`) traffic from `client1` (`10.200.1.10`) through `r1` and `r2` to `client2` (`10.200.2.10`) produces matching IPFIX-derived JSON flow records in `/var/lib/goflow/flows.jsonl` with realistic byte and packet counts.
4. **Dashboard renders real data (Centerpiece Proof 2)**: Grafana's provisioned Prometheus datasource (`goflow-prometheus`) passes health checks, dashboard `goflow-lab-flows` loads with panels referencing real flow metrics, and executing a live panel query through Grafana's `/api/ds/query` API returns the matching `10.200.1.10 -> 10.200.2.10:8081` flow series and byte totals.
5. **Live freshness**: Sending a brand-new 320 KB TCP transfer to a distinct port (`10.200.2.10:9091`) produces new flow records in `flows.jsonl` and strictly increases the matching series returned by Grafana's `/api/ds/query` endpoint within seconds.
6. **Clean teardown and reproducibility**: Running `make clean && make up` destroys all containers, networks, and volumes, rebuilds the stack from scratch, and reproduces Checks 1–4 cleanly.

## Topology & Pipeline Summary

All networks are private RFC 1918 subnets marked `internal: true` with **zero published host ports**. Every API verification and log/file inspection runs from inside the isolated management network via `docker compose exec -T toolbox ...`.

```text
Data Plane (OSPF Area 0 routed via FRR zebra + ospfd)
=====================================================

+--------------------+       client1_net        +--------------------+       transit_net        +--------------------+       client2_net        +--------------------+
|      client1       |     10.200.1.0/24        |         r1         |     10.200.12.0/24       |         r2         |     10.200.2.0/24        |      client2       |
|   10.200.1.10      +--------------------------+ 10.200.1.1         |         10.200.12.2      +--------------------+ 10.200.2.1               +--------------------+
|                    |                          |   10.200.12.1 <----+--------------------------+   (FRR ospfd)      |                          |   10.200.2.10      |
+--------------------+                          |  [softflowd probe] |                          +--------------------+                          | TCP sinks:         |
                                                |   10.200.10.11     |                                                                          |  :8081 (primary)   |
                                                +---------+----------+                                                                          |  :9091 (freshness) |
                                                          |                                                                                     +--------------------+
                                                          | IPFIX v10 (UDP/4739), 1-in-1 sampling
                                                          v
Management & Observability Plane (mgmt_net: 10.200.10.0/24, internal: true)
===========================================================================

+----------------------+    /var/lib/goflow/flows.jsonl    +----------------------+     scrape (2s)     +----------------------+      proxy      +----------------------+
|       goflow2        |  ---(shared goflow_data vol)--->  |     flow-metrics     |  <----------------- |      prometheus      |  <------------  |       grafana        |
|    10.200.10.10      |                                   |  10.200.10.20:9105   |                     |  10.200.10.30:9090   |                 |  10.200.10.40:3000   |
| UDP :4739 / :6343    |  <---------- scrape (2s) -------- | (Python stdlib HTTP) |                     +----------------------+                 | UID: goflow-lab-flows|
| HTTP :8080/metrics   |     (directly by prometheus)      +----------------------+                                                              +----------------------+
+----------------------+                                                                                                                                    ^
                                                                                                                                                            |
                                                                          +----------------------+                                                          |
                                                                          |       toolbox        | --- curl / jq / python3 (API queries & checks) ----------+
                                                                          |    10.200.10.50      | --- mounts goflow_data:/var/lib/goflow:ro
                                                                          +----------------------+
```

### How the Pipeline Works

- **Routing (`r1`, `r2`)**: Both routers run FRRouting (`quay.io/frrouting/frr:10.4.0`) with `zebra` and `ospfd` in area 0 and IPv4 forwarding enabled (`net.ipv4.ip_forward=1`). `client1` uses `10.200.1.1` as its default gateway and `client2` uses `10.200.2.1`, so all client-to-client traffic traverses `r1 <-> r2`.
- **Why `softflowd` IPFIX on `r1`**: FRR is a control-plane routing suite and does not natively export NetFlow/IPFIX from the Linux kernel forwarding path. `softflowd` 1.1.0 fills that role as a clean userspace flow probe configured via `/etc/softflowd/softflowd.conf`. At startup, `r1` dynamically detects whichever interface owns `10.200.12.1` (`transit_net`) rather than hardcoding `eth0`/`eth1`, ensuring `softflowd` observes all routed client traffic without capturing its own IPFIX export packets sent over `mgmt_net`. It exports IPFIX (`-v 10`) to `10.200.10.10:4739` with 1-in-1 lab sampling (`-s 1`) and fast lab flush timers (`expint=2`, `maxlife=5`, `general=4`, `tcp=4`, `tcp.fin=2`, `tcp.rst=2`, `udp=4`, `icmp=3`).
- **Collector (`goflow2`)**: `netsampler/goflow2:v2.2.7` listens on `netflow://:4739,sflow://:6343`, exposes collector metrics on `:8080/metrics`, and writes decoded newline-delimited JSON flow records (`-format json -transport file`) to `/var/lib/goflow/flows.jsonl` on the shared `goflow_data` Docker volume.
- **Metrics Bridge (`flow-metrics`)**: A small Python stdlib exporter (`metrics-bridge/flow_exporter.py`) mounts `goflow_data` read-only, tails `/var/lib/goflow/flows.jsonl` incrementally (tracking inode and byte offset), and exposes Prometheus metrics on `:9105/metrics`:
  - `goflow_flow_bytes_total`
  - `goflow_flow_packets_total`
  - `goflow_flow_records_total`
  - `goflow_collector_records_parsed_total`
  - `goflow_collector_parse_errors_total`
  - `goflow_collector_last_flow_timestamp_seconds`
  - Flow counters carry labels `src_addr`, `dst_addr`, `proto`, `dst_port`, and `sampler_address`.
- **Prometheus & Grafana**: Prometheus (`prom/prometheus:v2.55.1`) scrapes `flow-metrics:9105` and `goflow2:8080` every `2s`. Grafana (`grafana/grafana:11.5.2`) auto-provisions the Prometheus datasource (`uid: goflow-prometheus`) and dashboard (`uid: goflow-lab-flows`, title *GoFlow2 Lab — Live Flow Telemetry*) from `grafana/provisioning/` and `grafana/dashboards/`.

### Addressing Table

| Network | Subnet (`internal: true`) | Service | Static IP | Role |
| :--- | :--- | :--- | :--- | :--- |
| `client1_net` | `10.200.1.0/24` | `r1` | `10.200.1.1` | Default gateway for `client1` |
| `client1_net` | `10.200.1.0/24` | `client1` | `10.200.1.10` | Traffic source |
| `transit_net` | `10.200.12.0/24` | `r1` | `10.200.12.1` | OSPF transit & `softflowd` capture interface |
| `transit_net` | `10.200.12.0/24` | `r2` | `10.200.12.2` | OSPF transit peer |
| `client2_net` | `10.200.2.0/24` | `r2` | `10.200.2.1` | Default gateway for `client2` |
| `client2_net` | `10.200.2.0/24` | `client2` | `10.200.2.10` | Traffic sink (`:8081` primary, `:9091` freshness) |
| `mgmt_net` | `10.200.10.0/24` | `goflow2` | `10.200.10.10` | Collector (`UDP 4739`, `UDP 6343`, `HTTP 8080`) |
| `mgmt_net` | `10.200.10.0/24` | `r1` | `10.200.10.11` | IPFIX export source interface |
| `mgmt_net` | `10.200.10.0/24` | `flow-metrics` | `10.200.10.20` | JSONL-to-Prometheus bridge (`HTTP 9105`) |
| `mgmt_net` | `10.200.10.0/24` | `prometheus` | `10.200.10.30` | Metrics scraper & TSDB (`HTTP 9090`) |
| `mgmt_net` | `10.200.10.0/24` | `grafana` | `10.200.10.40` | Dashboards & query API (`HTTP 3000`) |
| `mgmt_net` | `10.200.10.0/24` | `toolbox` | `10.200.10.50` | In-network test & inspection utility |

### Pinned Images Table

| Service(s) | Base / Runtime Image | Notes |
| :--- | :--- | :--- |
| `r1`, `r2` | `quay.io/frrouting/frr:10.4.0` | Adds `softflowd`, `iputils`, `procps`, `iproute2` |
| `goflow2` | `netsampler/goflow2:v2.2.7` | Official GoFlow2 collector binary |
| `client1`, `client2`, `toolbox` | `alpine:3.21` | Client traffic tools & in-network API toolbox |
| `flow-metrics` | `alpine:3.21` | Python 3 stdlib JSONL-to-Prometheus exporter |
| `prometheus` | `prom/prometheus:v2.55.1` | 2-second scrape interval |
| `grafana` | `grafana/grafana:11.5.2` | Provisioned datasource & dashboard as code |

## How to Run

### Quick Commands

```bash
# Build images and bring up all containers
make up

# Run the full automated verification suite (Checks 0 through 6, including clean teardown & repro)
make test

# Run Checks 0 through 5 without tearing down the stack
./tests/run-tests.sh --skip-repro

# Inspect container status and OSPF / exporter health
make status

# Generate traffic manually (primary: 10 pings + 384 KB TCP :8081; freshness: 320 KB TCP :9091)
./traffic/generate-traffic.sh primary
./traffic/generate-traffic.sh freshness

# Tear down containers, networks, and named volumes
make clean
```

> If `make` is not installed on the host, the equivalent commands are `docker compose up -d --build`, `./tests/run-tests.sh`, `docker compose ps`, and `docker compose down -v --remove-orphans`. `tests/run-tests.sh` automatically falls back to `docker compose` when `make` is absent.

### Expected Results Per Check

| Check | What It Verifies | Expected Passing Outcome |
| :--- | :--- | :--- |
| **Check 0** | Zero published host ports | No `ports:` entries in `docker-compose.yml` and zero host port bindings reported by `docker inspect` across all lab containers. |
| **Check 1** | Collector up | `goflow2` is running; logs and `http://goflow2:8080/metrics` confirm active IPFIX/NetFlow (`4739`) and sFlow (`6343`) listeners. |
| **Check 2** | Exporter configured | `r1`'s `/etc/softflowd/softflowd.conf` specifies target `10.200.10.10:4739` and sampling `1`; `softflowd` is running; `softflowctl statistics` succeeds. |
| **Check 3** | Flows arrive (Centerpiece 1) | After OSPF convergence and `./traffic/generate-traffic.sh primary`, `/var/lib/goflow/flows.jsonl` gains matching `10.200.1.10 -> 10.200.2.10:8081` records with byte delta `>= 100000` and nonzero packets (plus ICMP records if captured). |
| **Check 4** | Dashboard renders data (Centerpiece 2) | Grafana datasource `goflow-prometheus` health is `OK`; dashboard `goflow-lab-flows` references `goflow-prometheus` and `goflow_flow_bytes_total`; Grafana `/api/ds/query` returns non-empty frames for `10.200.1.10 -> 10.200.2.10:8081` with `>= 100000` bytes. |
| **Check 5** | Fresh-flow freshness | Running `./traffic/generate-traffic.sh freshness` (`dst_port=9091`, 320 KB TCP) adds `>= 50000` bytes in `/var/lib/goflow/flows.jsonl` and strictly increases Grafana `/api/ds/query` output for `dst_port="9091"` by `>= 50000` bytes. |
| **Check 6** | Clean teardown & reproducibility | `make clean && make up` rebuilds from a blank slate and reproduces Checks 0–4 with all assertions passing. |

A full saved passing test run transcript is recorded at [tests/transcript.txt](tests/transcript.txt).

## Honest Limits

This repository is a focused teaching and verification lab, not a production telemetry stack:

- **Unrealistic lab sampling and flush timers**: `softflowd` runs with 1-in-1 sampling (`-s 1`) and 2–5 second timeouts so small lab transfers appear in Grafana immediately. Production networks typically sample at 1-in-1,000 to 1-in-10,000+ (sFlow or sampled IPFIX/NetFlow) with 30–300 second active/inactive timers to protect router CPU and collector bandwidth.
- **Teaching pipeline instead of production storage**: Writing JSONL to a Docker volume and scraping per-flow labels through a Python bridge (`flow-metrics`) into Prometheus is intentionally simple and inspectable, but Prometheus is not suited for high-cardinality 5-tuple flow records at scale. Production GoFlow2 deployments stream protobuf/JSON into Kafka or Redpanda and store/query flows in a columnar or flow-native backend such as ClickHouse (e.g., Akvorado), Elastiflow, VictoriaMetrics (with bounded aggregation), or a dedicated flow TSDB.
- **Flow metadata, not full packet capture**: IPFIX and sFlow record sampled/aggregated flow metadata (addresses, ports, protocols, byte/packet counts, and exporter address). They do not capture packet payloads, per-packet TCP flag sequences, or deep application diagnostics — use `tcpdump`/PCAP when full packet inspection is required.
- **Single collector, no HA or transport security**: There is one `goflow2` instance with unencrypted UDP export, no failover, no backpressure queue, and local ephemeral volume storage.

## Documented Throwaway Lab Fixtures

The following credentials are hardcoded **strictly for this isolated throwaway lab** (zero published host ports, `internal: true` Docker networks only) and must never be reused outside this lab:

| Component | Fixture | Value | Scope |
| :--- | :--- | :--- | :--- |
| Grafana (`grafana`) | Admin username | `admin` | Lab-only (throwaway) |
| Grafana (`grafana`) | Admin password | `goflow-lab-admin-2026` | Lab-only (throwaway) |
