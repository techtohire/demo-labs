# Prometheus + SNMP Exporter + Grafana Network Monitoring Lab

A reproducible, five-container Docker Compose lab demonstrating end-to-end network interface telemetry: an FRRouting router (`r1-core`) queried over SNMP v2c (`IF-MIB`) by the Prometheus SNMP Exporter, scraped into Prometheus, and visualized in a pre-provisioned Grafana dashboard.

All traffic stays strictly inside a private Docker bridge network (`lab_net`) with **zero host ports published**. Every verification check, SNMP query, HTTP API call, and traffic test runs from an isolated `lab-toolbox` container on the same network.

---

## Architecture

```text
+---------------------------------------------------------------------------------+
|                         Docker bridge: lab_net (172.28.10.0/24)                 |
|                            Gateway: 172.28.10.1 | Host ports: NONE              |
|                                                                                 |
|  +----------------------+    SNMP v2c (UDP/161)     +------------------------+  |
|  | lab-device (r1-core) | <------------------------ |   lab-snmp-exporter    |  |
|  |   172.28.10.10       |   IF-MIB / system OIDs    |     172.28.10.20       |  |
|  |   dummy0:            |   community: labread      |   HTTP :9116 /snmp     |  |
|  |   10.255.0.1/32      |                           +-----------+------------+  |
|  |   FRR 10.4.0 + snmpd |                                       ^               |
|  +----------+-----------+                                       | HTTP scrape   |
|             ^                                                   | (5s interval) |
|             | ICMP traffic & direct snmpget/snmpwalk            |               |
|             |                                       +-----------+------------+  |
|  +----------+-----------+                           |     lab-prometheus     |  |
|  |     lab-toolbox      | ---- HTTP/API checks ---> |     172.28.10.30       |  |
|  |    172.28.10.50      |      (9116, 9090, 3000)   |     HTTP :9090         |  |
|  |  net-snmp, curl, jq  |                           |  vol: prometheus_data  |  |
|  +----------------------+                           +-----------+------------+  |
|                                                                 ^               |
|                                                                 | PromQL proxy  |
|                                                     +-----------+------------+  |
|                                                     |      lab-grafana       |  |
|                                                     |     172.28.10.40       |  |
|                                                     |     HTTP :3000         |  |
|                                                     |  vol: grafana_data     |  |
|                                                     +------------------------+  |
+---------------------------------------------------------------------------------+
```

### Data Path

1. **Managed Device (`lab-device` / `r1-core`)** — Runs FRRouting (`zebra`, `staticd`, `mgmtd`) alongside Net-SNMP `snmpd` on `udp:161` ([device/entrypoint.sh](device/entrypoint.sh), [device/frr.conf](device/frr.conf), [device/snmpd.conf](device/snmpd.conf)). On startup, `entrypoint.sh` brings up a `dummy0` loopback interface (`10.255.0.1/32`) so the device exposes `lo`, `eth0`, and `dummy0`.
2. **SNMP Exporter (`lab-snmp-exporter`)** — Serves HTTP on port `9116` using [snmp_exporter/snmp.yml](snmp_exporter/snmp.yml). When scraped at `/snmp?target=172.28.10.10&module=if_mib&auth=labread_v2`, it walks the `ifTable` (`1.3.6.1.2.1.2`) and `ifXTable` (`1.3.6.1.2.1.31.1.1`) OID trees plus `sysUpTime`/`sysName` and translates 64-bit IF-MIB counters (`ifHCInOctets`, `ifHCOutOctets`, etc.) into Prometheus exposition format.
3. **Prometheus (`lab-prometheus`)** — Configured in [prometheus/prometheus.yml](prometheus/prometheus.yml) with a 5-second `scrape_interval` and `evaluation_interval`. Uses the standard multi-target exporter relabeling pattern: static target `172.28.10.10` is rewritten into the `?target=` query parameter and preserved as the `instance` label while the scrape request is sent to `172.28.10.20:9116/snmp`. Recording rules in [prometheus/rules/interface_rules.yml](prometheus/rules/interface_rules.yml) compute `device:if_in_bps:rate1m` and `device:if_out_bps:rate1m`.
4. **Grafana (`lab-grafana`)** — Provisions the Prometheus datasource (`uid: prometheus-lab`, `http://172.28.10.30:9090`) via [grafana/provisioning/datasources/prometheus.yml](grafana/provisioning/datasources/prometheus.yml) and loads the four-panel dashboard **Device Interface Traffic (SNMP IF-MIB)** (`uid: netops-if-traffic`) via [grafana/provisioning/dashboards/dashboards.yml](grafana/provisioning/dashboards/dashboards.yml) and [grafana/dashboards/interface-traffic.json](grafana/dashboards/interface-traffic.json):
   - *Inbound Traffic (bps)* — `rate(ifHCInOctets{instance="172.28.10.10"}[1m]) * 8`
   - *Outbound Traffic (bps)* — `rate(ifHCOutOctets{instance="172.28.10.10"}[1m]) * 8`
   - *Interface Operational Status* — `ifOperStatus{instance="172.28.10.10"}`
   - *Interface HC Octet Counters* — raw `ifHCInOctets` and `ifHCOutOctets`
5. **Verification Toolbox (`lab-toolbox`)** — Utility container on `lab_net` carrying `net-snmp-tools`, `curl`, `jq`, `iputils`, `iproute2`, and `bash` so the proof suite can exercise every hop without publishing any host ports.

---

## Addressing Plan & Inventory

- **Docker Network:** `lab_net` (`driver: bridge`, subnet `172.28.10.0/24`, gateway `172.28.10.1`)
- **Published Host Ports:** None (`0` ports exposed to the host)

| Service | Container Name | Hostname | Fixed IP (`lab_net`) | Extra Interface | Image / Base Tag | Service Port (Internal) | Persistent Volume |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `device` | `lab-device` | `r1-core` | `172.28.10.10` | `dummy0` (`10.255.0.1/32`), `lo` | Built from `./device` (`quay.io/frrouting/frr:10.4.0`) | `udp/161` (`snmpd`) | None |
| `snmp-exporter` | `lab-snmp-exporter` | — | `172.28.10.20` | — | `prom/snmp-exporter:v0.27.0` | `tcp/9116` (`/snmp`) | None |
| `prometheus` | `lab-prometheus` | — | `172.28.10.30` | — | `prom/prometheus:v2.55.1` | `tcp/9090` | `prometheus_data` (`/prometheus`) |
| `grafana` | `lab-grafana` | — | `172.28.10.40` | — | `grafana/grafana:11.5.2` | `tcp/3000` | `grafana_data` (`/var/lib/grafana`) |
| `toolbox` | `lab-toolbox` | — | `172.28.10.50` | — | Built from `./toolbox` (`alpine:3.21`) | None (`sleep infinity`) | None |

### Persistent Volumes

- **`prometheus_data`** (`/prometheus`) and **`grafana_data`** (`/var/lib/grafana`) are named Docker volumes defined in [docker-compose.yml](docker-compose.yml).
- They **persist across `down` / `up` restarts** (`docker compose down` followed by `docker compose up -d`) by design, preserving Prometheus TSDB data and Grafana's internal SQLite database.
- Running **`make clean`** or **`./scripts/lab.sh clean`** executes `docker compose down -v --remove-orphans`, which removes both named volumes for a completely clean cold start.

---

## Documented Throwaway Lab Fixtures

> **Lab-only fixtures — never reuse in production.** These values are intentionally documented, hardcoded throwaway credentials scoped exclusively to the private `lab_net` bridge network:

| Component | Fixture | Value | Defined In |
| --- | --- | --- | --- |
| SNMP v2c agent & exporter | Read-only community string | `labread` (view `system_if`: `.1.3.6.1.2.1.1`, `.1.3.6.1.2.1.2`, `.1.3.6.1.2.1.31`) | [device/snmpd.conf](device/snmpd.conf), [snmp_exporter/snmp.yml](snmp_exporter/snmp.yml) |
| Grafana web/API | Admin username / password | `admin` / `labgrafana` (`GF_USERS_ALLOW_SIGN_UP=false`, `GF_AUTH_ANONYMOUS_ENABLED=false`) | [docker-compose.yml](docker-compose.yml) |

---

## How to Run

### With `make`

```bash
make up      # Build images and start all 5 containers (docker compose up -d --build)
make test    # Run the 6-check end-to-end proof suite (./tests/run-tests.sh)
make down    # Stop and remove containers, preserving named volumes (docker compose down)
make clean   # Full teardown including prometheus_data and grafana_data (docker compose down -v --remove-orphans)
```

### Without `make` (`scripts/lab.sh`)

For environments where `make` is not installed, [scripts/lab.sh](scripts/lab.sh) exposes the exact same commands:

```bash
./scripts/lab.sh up
./scripts/lab.sh test
./scripts/lab.sh down
./scripts/lab.sh clean
```

### Live Traffic Generation During Verification

To verify that Prometheus `rate()` calculations reflect real changing interface counters rather than static snapshots, Check 4 in [tests/run-tests.sh](tests/run-tests.sh) generates live ICMP traffic from `lab-toolbox` to `lab-device` (`172.28.10.10`):

```bash
docker exec lab-toolbox ping -c 35 -i 0.25 -s 1024 172.28.10.10
```

That sends 35 ICMP echo requests with 1024-byte payloads spaced 0.25 seconds apart (~8.7 seconds total), followed by a 6-second wait (`sleep 6`). Because Prometheus scrapes every 5 seconds, this guarantees at least two fresh scrapes capture the counter delta before evaluating `rate(ifHCInOctets{instance="172.28.10.10"}[1m])` and `rate(ifHCOutOctets{instance="172.28.10.10"}[1m])`.

---

## Test Evidence Explained

### Observed Cold-Start Proof Run

Executed from a completely clean state (`docker compose down -v && docker compose up -d && ./tests/run-tests.sh`):

```text
=== Prometheus + SNMP Exporter + Grafana Lab Proof Suite ===
[PASS] Check 1 (Containers & Prometheus config): all 5 containers running (lab-device lab-snmp-exporter lab-prometheus lab-grafana lab-toolbox); promtool:   SUCCESS: 2 rules found
[PASS] Check 2 (Direct SNMP v2c IF-MIB query): sysName=r1-core; interfaces(3)=[lo,eth0,dummy0]; ifHCInOctets(3 rows, eth0 sample=11063); ifHCOutOctets(3 rows, eth0 sample=9429)
[PASS] Check 3 (SNMP Exporter scrape endpoint): HTTP 200; ifHCInOctets{ifDescr="eth0",ifIndex="2",ifName="eth0"} 11063 | ifHCOutOctets{ifDescr="eth0",ifIndex="2",ifName="eth0"} 9429
[PASS] Check 4 (Prometheus scrape, live traffic & rate()): target=up; eth0 counters in=9876 out=6022; traffic=(35 packets transmitted, 35 received, 0% packet loss, time 8702ms); eth0 rate in=861.4522833333332 B/s, out=1034.0579666666665 B/s
[PASS] Check 5 (Grafana provisioning & live proxy query): health=ok; datasource=Prometheus(prometheus, uid=prometheus-lab); dashboard=netops-if-traffic ('Device Interface Traffic (SNMP IF-MIB)'); PromQL verified; proxy eth0=7452.807706666666 bps
[INFO] Check 6 (Reproducibility after down/up restart): running docker compose down && docker compose up -d ...
[PASS] Check 6a (Post-restart Check 2: Direct SNMP): sysName=r1-core; interfaces(3)=[lo,eth0,dummy0]; ifHCInOctets(3 rows, eth0 sample=10584); ifHCOutOctets(3 rows, eth0 sample=8929)
[PASS] Check 6b (Post-restart Check 3: SNMP Exporter): HTTP 200; ifHCInOctets{ifDescr="eth0",ifIndex="2",ifName="eth0"} 10584 | ifHCOutOctets{ifDescr="eth0",ifIndex="2",ifName="eth0"} 8929
[PASS] Check 6c (Post-restart Check 4: Prometheus & rate()): target=up; eth0 counters in=9358 out=6022; traffic=(35 packets transmitted, 35 received, 0% packet loss, time 8702ms); eth0 rate in=931.5819800000002 B/s, out=1122.3621686666668 B/s
[PASS] Check 6 (Reproducibility after down/up restart): clean down/up succeeded and post-restart Checks 2, 3, and 4 all passed
=== Summary: 9 passed, 0 failed ===
```

### What Each Check Proves

1. **Check 1 — Containers & Prometheus Config Validation**
   - Inspects Docker container states for all five services (`lab-device`, `lab-snmp-exporter`, `lab-prometheus`, `lab-grafana`, `lab-toolbox`) and runs `promtool check config /etc/prometheus/prometheus.yml` inside `lab-prometheus`.
   - **Proves:** Every service is up on `lab_net` and both `prometheus.yml` and the 2 recording rules in `interface_rules.yml` pass static validation (`SUCCESS: 2 rules found`).
2. **Check 2 — Direct SNMP v2c IF-MIB Query**
   - Runs `snmpget` and `snmpwalk` from `lab-toolbox` against `172.28.10.10` using community `labread` on OIDs `1.3.6.1.2.1.1.5.0` (`sysName`), `1.3.6.1.2.1.2.2.1.2` (`ifDescr`), `1.3.6.1.2.1.31.1.1.1.6` (`ifHCInOctets`), and `1.3.6.1.2.1.31.1.1.1.10` (`ifHCOutOctets`).
   - **Proves:** `snmpd` on `r1-core` answers IF-MIB queries over UDP/161, exposes all three interfaces (`lo`, `eth0`, `dummy0`), and serves 64-bit `Counter64` values (observed `eth0` sample: `11063` bytes in, `9429` bytes out).
3. **Check 3 — SNMP Exporter Scrape Endpoint**
   - Fetches `http://172.28.10.20:9116/snmp?target=172.28.10.10&module=if_mib&auth=labread_v2` via `curl` from `lab-toolbox`.
   - **Proves:** The SNMP exporter parses `snmp.yml`, walks `r1-core` using auth profile `labread_v2`, performs index lookups to attach `ifIndex`, `ifDescr`, and `ifName` labels, and returns HTTP `200` with matching `eth0` counters (`11063` in, `9429` out).
4. **Check 4 — Prometheus Scrape Target, Live Traffic & `rate()`**
   - Queries `/api/v1/targets` to confirm scrape target `172.28.10.10` has `health=up`, verifies raw `ifHCInOctets` and `ifHCOutOctets` series exist (`eth0` baseline `9876` in / `6022` out), injects live ICMP traffic (`35 packets transmitted, 35 received, 0% packet loss, time 8702ms`), waits 6 seconds across the 5-second scrape interval, and evaluates PromQL `rate(ifHCInOctets{instance="172.28.10.10"}[1m])` and `rate(ifHCOutOctets{instance="172.28.10.10"}[1m])`.
   - **Proves:** End-to-end ingestion into Prometheus TSDB and live counter-to-rate computation work, producing positive observed rates on `eth0` (`861.45 B/s` in, `1034.06 B/s` out).
5. **Check 5 — Grafana Datasource Provisioning, Dashboard & Live Proxy Query**
   - Queries Grafana's `/api/health`, `/api/datasources/uid/prometheus-lab`, `/api/search?query=Interface`, `/api/dashboards/uid/netops-if-traffic`, and executes a live PromQL query (`rate(ifHCInOctets{instance="172.28.10.10"}[1m]) * 8`) through `/api/datasources/proxy/uid/prometheus-lab/api/v1/query`.
   - **Proves:** Grafana datasource provisioning (`Prometheus`, uid `prometheus-lab`) and file-based dashboard provisioning (`netops-if-traffic`, *"Device Interface Traffic (SNMP IF-MIB)"*) loaded cleanly, the dashboard panels contain the expected `rate(ifHCInOctets/ifHCOutOctets)` PromQL expressions, and Grafana's backend proxy returns live bits-per-second telemetry from Prometheus (observed `eth0`: `7452.81 bps`).
6. **Check 6 (6a, 6b, 6c) — Reproducibility Across `down` / `up` Restart**
   - Executes `docker compose down && docker compose up -d`, waits for all five containers to return to running state, and re-runs Checks 2, 3, and 4 (`6a`, `6b`, `6c`).
   - **Proves:** Device initialization (`dummy0`, FRR, `snmpd`), exporter scraping, and Prometheus collection recover cleanly with zero manual intervention (`r1-core` counters `10584` in / `8929` out, post-restart `eth0` rates `931.58 B/s` in / `1122.36 B/s` out; **9 passed, 0 failed**).

---

## Honest Limits

- **SNMP v2c is plaintext lab grade:** Community strings (`labread`) and SNMP payloads are unencrypted over UDP/161. In production networks, use **SNMP v3 (`authPriv`)** with SHA-256/AES encryption and source-IP ACLs on management interfaces.
- **Single simulated device & minimal operational scope:** The lab models one FRRouting router (`r1-core` with `zebra`, `staticd`, and `mgmtd` only — no BGP/OSPF peers), relies on local single-node Prometheus TSDB storage with default short-term local retention, and includes **no Alertmanager or alert routing**.
- **Basic IF-MIB coverage only:** [snmp_exporter/snmp.yml](snmp_exporter/snmp.yml) covers core `system` OIDs (`sysUpTime`, `sysName`) and standard IF-MIB `ifTable`/`ifXTable` status and octet/packet/error counters only. Routing-protocol MIBs (BGP4-MIB, OSPF-MIB), hardware sensors, and vendor-specific enterprise MIBs are intentionally out of scope.
- **Read-only provisioned Grafana state:** Both the datasource (`editable: false`) and the dashboard provider (`allowUiUpdates: false`, `disableDeletion: true`, mounted `:ro`) disallow UI edits and enforce the repository's provisioning files on reload by design.
