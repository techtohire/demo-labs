# Prometheus SNMP Exporter + Alertmanager Lab

A reproducible, local NetOps lab running inside an Ubuntu 24.04 lab VM (`~/snmp-lab`) that builds an end-to-end SNMP monitoring and alerting pipeline for a simulated edge router (`edge-rtr1`) using official Prometheus container images:

- **`prom/snmp-generator`** — compiles standard IETF RFC MIBs (`IF-MIB`, `BGP4-MIB`, and dependencies) from `generator/generator.yml` into `snmp_exporter/snmp.yml` at setup time (no MIB files committed to Git).
- **`prom/snmp-exporter`** (`v0.31.0`) — scrapes `edge-rtr1:1161` over SNMPv2c and exposes labeled IF-MIB and BGP4-MIB Prometheus metrics.
- **`prom/prometheus`** (`v3.17.0`) — polls `snmp-exporter` every 5 seconds, evaluates three network alert rules (`InterfaceDown`, `InterfaceHighUtilization`, `BGPPeerDown`), and forwards firing alerts to Alertmanager.
- **`prom/alertmanager`** (`v0.35.1`) — routes alerts by `severity` (`netops-critical`, `netops-warning`, `netops-default`), groups related critical alerts per router (`group_by: ['instance', 'severity']`), and supports maintenance silences.
- **Simulated SNMPv2c router (`sim/`)** — a small `python:3.12-slim` container (`edge-rtr1`, `192.0.2.1`) answering SNMPv2c `GET`, `GETNEXT`, and `GETBULK` with real-time 64-bit `Counter64` octet counters and live JSON state reload (no container restart required).

All router addresses use RFC 5737 documentation ranges (`192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`) and RFC 5398 documentation ASNs (`64512`, `64513`). All host ports bind strictly to `127.0.0.1`.

## Architecture

```text
  sim/set-state.py (live JSON updates, atomic reload)
          │
          ▼
  ┌─────────────────────────┐       SNMPv2c UDP/1161        ┌─────────────────────────┐
  │ snmp-sim (edge-rtr1)    │ ◄──────────────────────────── │ prom/snmp-exporter      │
  │ 127.0.0.1:1161/udp      │    IF-MIB + BGP4-MIB          │ 127.0.0.1:9116/tcp      │
  └─────────────────────────┘                               └───────────┬─────────────┘
                                                                        ▲
  generator/generator.yml + RFC MIBs ──► prom/snmp-generator ──► snmp_exporter/snmp.yml
                                                                        │
                                                           HTTP /snmp   │ (every 5s)
                                                                        ▼
  ┌─────────────────────────┐      Alertmanager API v2      ┌─────────────────────────┐
  │ prom/alertmanager       │ ◄──────────────────────────── │ prom/prometheus         │
  │ 127.0.0.1:9093/tcp      │   severity routing & groups   │ 127.0.0.1:9090/tcp      │
  └─────────────────────────┘                               └─────────────────────────┘
```

## Published Ports (`127.0.0.1` only)

| Service | Image | Bind Address & Port | Purpose |
| --- | --- | --- | --- |
| `prometheus` | `prom/prometheus:v3.17.0` | `127.0.0.1:9090/tcp` | PromQL UI (`/query`), Alerts UI (`/alerts`), HTTP API |
| `alertmanager` | `prom/alertmanager:v0.35.1` | `127.0.0.1:9093/tcp` | Alertmanager UI (`/`), silences, alert groups, API v2 |
| `snmp-exporter` | `prom/snmp-exporter:v0.31.0` | `127.0.0.1:9116/tcp` | SNMP scrape proxy (`/snmp`) and exporter metrics (`/metrics`) |
| `snmp-sim` | Local `./sim` (`python:3.12-slim`) | `127.0.0.1:1161/udp` | Simulated `edge-rtr1` SNMPv2c responder (`community: public`) |
| `snmp-generator` | `prom/snmp-generator:v0.31.0` | none (`profiles: ["tools"]`, `network_mode: none`) | One-shot MIB compiler producing `snmp_exporter/snmp.yml` |

## Simulated Router Fixture (`edge-rtr1`)

Defined in `sim/state/router-state.baseline.json` (RFC 5737 / RFC 5398 fixtures only):

| Interface | `ifIndex` | `ifAlias` | `ifAdminStatus` / `ifOperStatus` | `ifHighSpeed` | Baseline Inbound / Outbound |
| --- | --- | --- | --- | --- | --- |
| `eth0` | `1` | `Transit-ISP-A (198.51.100.0/30)` | `1` (up) / `1` (up) | `1000` Mbps | `180` Mbps (`18%`) / `140` Mbps |
| `eth1` | `2` | `Transit-ISP-B (203.0.113.0/30)` | `1` (up) / `1` (up) | `1000` Mbps | `220` Mbps (`22%`) / `160` Mbps |
| `eth2` | `3` | `Core-Uplink-1 (192.0.2.0/30)` | `1` (up) / `1` (up) | `10000` Mbps | `1200` Mbps (`12%`) / `950` Mbps |
| `eth3` | `4` | `Spare-Port-AdminDown` | `2` (down) / `2` (down) | `1000` Mbps | `0` Mbps (`0%`) / `0` Mbps |

BGP peers:
- `198.51.100.2` — AS `64512`, `bgpPeerState=6` (`established`), `bgpPeerFsmEstablishedTime=86400`
- `203.0.113.2` — AS `64513`, `bgpPeerState=6` (`established`), `bgpPeerFsmEstablishedTime=43200`

## Run From Scratch (`~/snmp-lab`)

Run inside `~/snmp-lab` in the Ubuntu 24.04 lab VM (Docker Engine + Docker Compose v2 + `python3` + `curl` + `jq`):

### 1. Start the simulator and verify SNMP walks

```bash
cd ~/snmp-lab
python3 sim/set-state.py reset
docker compose up -d --build snmp-sim
docker compose exec -T snmp-sim snmpwalk -v2c -c public -On 127.0.0.1:1161 1.3.6.1.2.1.1
docker compose exec -T snmp-sim snmpwalk -v2c -c public -On 127.0.0.1:1161 1.3.6.1.2.1.31.1.1.1
docker compose exec -T snmp-sim snmpbulkwalk -v2c -c public -On 127.0.0.1:1161 1.3.6.1.2.1.15.3.1
```

### 2. Fetch RFC MIBs and generate `snmp_exporter/snmp.yml`

Downloaded MIB files live in `generator/mibs/` and are gitignored; `snmp_exporter/snmp.yml` is also generated at setup time and gitignored.

```bash
./generator/fetch-mibs.sh
mkdir -p snmp_exporter
LOCAL_UID="$(id -u)" LOCAL_GID="$(id -g)" \
  docker compose --profile tools run --rm -T snmp-generator
```

Validate the generated `snmp.yml`, Prometheus config, alert rules, and Alertmanager config before starting the stack:

```bash
docker run --rm \
  -v "$PWD/snmp_exporter/snmp.yml:/etc/snmp_exporter/snmp.yml:ro" \
  prom/snmp-exporter:v0.31.0 \
  --config.file=/etc/snmp_exporter/snmp.yml --dry-run

docker run --rm --entrypoint promtool \
  -v "$PWD/prometheus:/etc/prometheus:ro" \
  prom/prometheus:v3.17.0 \
  check config /etc/prometheus/prometheus.yml

docker run --rm --entrypoint promtool \
  -v "$PWD/prometheus:/etc/prometheus:ro" \
  prom/prometheus:v3.17.0 \
  check rules /etc/prometheus/rules/network-alerts.yml

docker run --rm --entrypoint amtool \
  -v "$PWD/alertmanager:/etc/alertmanager:ro" \
  prom/alertmanager:v0.35.1 \
  check-config /etc/alertmanager/alertmanager.yml
```

### 3. Start the full stack and verify health

```bash
docker compose up -d --build
docker compose ps
ss -lntup | grep -E ':(9090|9093|9116|1161)\b'
curl -fsS http://127.0.0.1:9090/-/ready
curl -fsS http://127.0.0.1:9093/-/ready
curl -fsS 'http://127.0.0.1:9116/snmp?target=edge-rtr1:1161&module=edge_router&auth=public_v2'
```

Open the light-theme web UIs locally inside the VM:
- Prometheus Alerts & Queries: `http://127.0.0.1:9090/alerts` and `http://127.0.0.1:9090/query`
- Alertmanager Alerts & Silences: `http://127.0.0.1:9093/`

### Replayable Step Scripts & Automated E2E Suite

| Script | Purpose |
| --- | --- |
| `./demo/reset.sh` | Tear down containers/volumes, remove `snmp_exporter/snmp.yml` and `generator/mibs/`, restore baseline router state |
| `./demo/01-preflight-and-walk.sh` | Reset state, start `snmp-sim`, walk System, IF-MIB (`ifTable`/`ifXTable`), and BGP4-MIB |
| `./demo/02-generate-snmp-config.sh` | Show `generator.yml`, fetch 7 RFC MIBs, run `prom/snmp-generator`, run `--dry-run`, `promtool`, and `amtool` |
| `./demo/03-start-stack-and-verify.sh` | Start full stack, check `127.0.0.1` bindings, scrape `/snmp`, wait for 6 baseline scrapes, run PromQL baselines |
| `./demo/04-scenario-interface-down.sh` | Scenario 1: `InterfaceDown` on `eth1` (`Pending -> Firing -> Resolved`) + confirm `eth3` stays silent |
| `./demo/05-scenario-high-util-silence.sh` | Scenario 2: `InterfaceHighUtilization` on `eth0` at 920 Mbps + Alertmanager silence -> resolved + expire silence |
| `./demo/06-scenario-bgp-peer-down.sh` | Scenario 3: `BGPPeerDown` (`198.51.100.2`) + `InterfaceDown` (`eth1`) grouped under `netops-critical` -> resolved |
| `./tests/run-e2e.sh` | Automated 10-step end-to-end verification suite with assertions on every check |

## Compose Runbook

| Task | Command |
| --- | --- |
| Start / rebuild stack | `docker compose up -d --build` |
| Check container health | `docker compose ps` |
| Verify loopback-only ports | `ss -lntu \| grep -E ':(9090\|9093\|9116\|1161)\b'` |
| Reload Prometheus config/rules | `curl -fsS -X POST http://127.0.0.1:9090/-/reload` |
| Reload Alertmanager config | `curl -fsS -X POST http://127.0.0.1:9093/-/reload` |
| Pick up regenerated `snmp.yml` | `docker compose up -d --force-recreate snmp-exporter` |
| Show simulated router state | `python3 sim/set-state.py show` |
| Stop stack (keep volumes) | `docker compose down` |
| Full clean reset for replay | `./demo/reset.sh` |

## Live Failure Scenarios

Watch each transition in Prometheus (`http://127.0.0.1:9090/alerts`) and Alertmanager (`http://127.0.0.1:9093/`). Both UIs default to a light theme.

### Scenario 1 — `InterfaceDown` (and proving admin-down ports stay silent)

Rule: `ifAdminStatus == 1 and ifOperStatus != 1` for `15s` (`severity: critical` -> `netops-critical`).

```bash
python3 sim/set-state.py interface eth1 down
# Watch Prometheus /alerts: InterfaceDown{ifName="eth1"} Pending -> Firing (15s)
# Watch Alertmanager /: active under receiver netops-critical
# Confirm eth3 (Spare-Port-AdminDown, admin=2, oper=2) does NOT alert
python3 sim/set-state.py interface eth1 up
# Watch InterfaceDown clear in Prometheus and Alertmanager
```

### Scenario 2 — `InterfaceHighUtilization` + Alertmanager Silence

Rule: `(rate(ifHCInOctets[30s]) * 8) / (ifHighSpeed * 1000000) > 0.80 and ifHighSpeed > 0` for `15s` (`severity: warning` -> `netops-warning`).

```bash
python3 sim/set-state.py traffic eth0 920
# Watch PromQL: (rate(ifHCInOctets[30s]) * 8) / (ifHighSpeed * 1000000) * 100 climb to ~92%
# Watch Prometheus /alerts: InterfaceHighUtilization{ifName="eth0"} Pending -> Firing
# Watch Alertmanager /: active under receiver netops-warning
# Silence in Alertmanager UI (Silences -> New Silence) or via POST /api/v2/silences
# Confirm alert state switches from active to suppressed
python3 sim/set-state.py traffic eth0 180
# Watch alert resolve, then expire the silence
```

### Scenario 3 — `BGPPeerDown` + Alertmanager Grouping

Rule: `bgpPeerState != 6` for `15s` (`severity: critical` -> `netops-critical`, grouped by `['instance', 'severity']`).

```bash
python3 sim/set-state.py bgp 198.51.100.2 down
python3 sim/set-state.py interface eth1 down
# Watch Prometheus /alerts: BGPPeerDown{bgpPeerRemoteAddr="198.51.100.2"} and InterfaceDown{ifName="eth1"} Pending -> Firing
# Watch Alertmanager / (or GET /api/v2/alerts/groups): both alerts grouped into 1 group
#   receiver=netops-critical, labels={instance="edge-rtr1", severity="critical"}
python3 sim/set-state.py bgp 198.51.100.2 up
python3 sim/set-state.py interface eth1 up
# Watch both alerts resolve cleanly
```

## What We Actually Observed

All raw outputs from the live run are stored under [`evidence/`](evidence/):

- **MIB fetch & generator (`evidence/02-generator.txt`)**: `./generator/fetch-mibs.sh` downloaded 7 RFC MIBs (`SNMPv2-SMI`, `SNMPv2-TC`, `SNMPv2-CONF`, `SNMPv2-MIB`, `IANAifType-MIB`, `IF-MIB`, `BGP4-MIB`). `prom/snmp-generator` logged `Generated metrics module=edge_router metrics=11` and wrote a 174-line `snmp_exporter/snmp.yml`. `prom/snmp-exporter` (`v0.31.0`) `--dry-run` logged `Configuration parsed successfully`.
- **Config validation (`evidence/03-config-checks.txt`)**: `promtool check config` (`1 rule files found`), `promtool check rules` (`3 rules found`), and `amtool check-config` (`SUCCESS`, `3 receivers`) passed with zero warnings or errors.
- **SNMP walks & exporter scrape (`evidence/01-snmpwalk.txt`, `evidence/04-exporter-scrape.txt`)**: `snmpwalk` and `snmpbulkwalk` against `127.0.0.1:1161` returned `sysName="edge-rtr1"`, 64-bit `Counter64` `ifHCInOctets`/`ifHCOutOctets`, and both BGP peers (`198.51.100.2` AS `64512`, `203.0.113.2` AS `64513`, state `6`). A live `/snmp` scrape completed in `0.022s` (`snmp_scrape_packets_sent=11`, `snmp_scrape_pdus_returned=37`, `snmp_scrape_packets_retried=0`), attaching `ifName`, `ifAlias`, `ifIndex`, and `bgpPeerRemoteAddr` labels.
- **Stack health & baseline PromQL (`evidence/05-promql-baseline.txt`, `evidence/09-stack-health.txt`)**: All 4 containers reported `Up (healthy)`, `ss -lntup` confirmed `127.0.0.1`-only bindings (`1161/udp`, `9116`, `9093`, `9090`), `/-/ready` returned `Prometheus Server is Ready.` and `OK`, and `edge-rtr1` scraped in `11.8ms`. Baseline inbound utilization measured `eth0: 18%`, `eth1: 22%`, `eth2: 12%`, `eth3: 0%` (`admin=2`, `oper=2`), with both BGP peers in state `6` and `0` active alerts.
- **Scenario 1 (`evidence/06-scenario-interface-down.txt`)**: After `interface eth1 down`, `InterfaceDown` went `pending` in `9s`, `firing` `15s` later, and `active` in Alertmanager (`netops-critical`, `0s`). `eth3` produced `[]` alerts. After `interface eth1 up`, Prometheus and Alertmanager resolved it in `10s`.
- **Scenario 2 (`evidence/07-scenario-high-util-and-silence.txt`)**: After `traffic eth0 920`, `InterfaceHighUtilization` entered `pending` in `35s` (at `91.98%`) and `firing` `14s` later (at `92.02%`), routing to `netops-warning`. Creating a silence via `POST /api/v2/silences` flipped Alertmanager alert state to `suppressed` in `1s`. Restoring `traffic eth0 180` resolved the alert in `10s`, and `DELETE /api/v2/silence/<id>` transitioned the silence to `expired`.
- **Scenario 3 (`evidence/08-scenario-bgp-peer-down.txt`)**: After `bgp 198.51.100.2 down` and `interface eth1 down`, `BGPPeerDown` and `InterfaceDown` entered `pending` in `9s` and `firing` `15s` later. `GET /api/v2/alerts/groups` returned one `netops-critical` group `{instance: "edge-rtr1", severity: "critical"}` containing both alerts. Restoring both resolved them in `10s`.
- **End-to-end suite (`evidence/10-e2e-run.txt`)**: `./tests/run-e2e.sh` passed `10/10` checks on both a warm run (`1m57s`) and a full cold-start run (`3m06s`).

### Real Issues Encountered and Fixed During Testing

1. **Prometheus v3.17.0 UI redirect and `HEAD` rejection**: Requesting `http://127.0.0.1:9090/` returns HTTP `302` redirecting to `/query`, and `HEAD` returns HTTP `405`. Health/UI checks were updated to use `GET` with redirect following (`curl -sSL`).
2. **Alphabetical label ordering in Prometheus exposition**: `snmp_exporter` outputs labels sorted alphabetically (`ifAlias` before `ifName`). Scrape verification checks match each label independently rather than assuming declaration order.
3. **Cold TSDB warm-up window for `rate(ifHCInOctets[30s])`**: After `docker compose down -v`, early scrapes only have 2 samples in the 30-second window (showing `~4.9%` on `eth0`). Waiting until `count_over_time(ifHCInOctets{ifName="eth0"}[30s]) >= 6` (~23 seconds at a 5-second scrape interval) produces steady-state `18.0%`.
4. **Single-file bind-mount inode on `snmp_exporter/snmp.yml`**: Regenerating `snmp_exporter/snmp.yml` on a warm stack creates a new host file inode, so an already-running `snmp-exporter` keeps reading the old inode until recreated with `docker compose up -d --force-recreate snmp-exporter`.
5. **64-bit `Counter64` support in the SNMP simulator**: Net-SNMP `pass`/`pass_persist` does not support `Counter64` (`ifHCInOctets`/`ifHCOutOctets`). Implementing `sim/agent.py` as a self-contained Python SNMPv2c responder provides native `Counter64`, `GET`, `GETNEXT`, and `GETBULK` handling with live JSON state reload.

## Known Limits

- **Simulated router**: `edge-rtr1` is a Python SNMPv2c simulator serving made-up interface and BGP counters rather than a physical router or NOS VM.
- **No committed MIB files**: Only `generator/generator.yml` and `generator/fetch-mibs.sh` are committed; running `prom/snmp-generator` requires internet access once to fetch the 7 standard RFC MIBs into `generator/mibs/`.
- **Local loopback & SNMPv2c**: Services listen only on `127.0.0.1`, and the simulator uses SNMPv2c (`public`) for lab simplicity. Production networks should use SNMPv3 (`authPriv`) with TLS/authentication in front of Prometheus and Alertmanager.
- **Stub Alertmanager receivers**: `netops-critical`, `netops-warning`, and `netops-default` demonstrate routing, grouping, and silences in the Alertmanager UI and API without external email, Slack, or PagerDuty credentials.

## Upstream Documentation & Image Links

- Prometheus SNMP Exporter repository: https://github.com/prometheus/snmp_exporter
- SNMP Exporter Generator README: https://github.com/prometheus/snmp_exporter/blob/main/generator/README.md
- SNMP Exporter Generator Format: https://github.com/prometheus/snmp_exporter/blob/main/generator/FORMAT.md
- Prometheus Alerting Rules documentation: https://prometheus.io/docs/prometheus/latest/configuration/alerting_rules/
- Alertmanager Configuration documentation: https://prometheus.io/docs/alertmanager/latest/configuration/
- Official Docker Hub images:
  - https://hub.docker.com/r/prom/prometheus
  - https://hub.docker.com/r/prom/alertmanager
  - https://hub.docker.com/r/prom/snmp-exporter
  - https://hub.docker.com/r/prom/snmp-generator
- IETF RFC references:
  - IF-MIB (RFC 2863): https://datatracker.ietf.org/doc/html/rfc2863
  - BGP4-MIB (RFC 4273): https://datatracker.ietf.org/doc/html/rfc4273
  - Documentation IPv4 ranges (RFC 5737): https://datatracker.ietf.org/doc/html/rfc5737
  - Documentation ASNs (RFC 5398): https://datatracker.ietf.org/doc/html/rfc5398


## Notes

- Image tags are pinned: `prom/prometheus:v3.17.0`, `prom/alertmanager:v0.35.1`, `prom/snmp-exporter:v0.31.0`, `prom/snmp-generator:v0.31.0`. The first draft used `latest`; the pinned tags resolve to the same image IDs that were tested.
- Re-verified from a clean `demo/reset.sh` with `tests/run-e2e.sh` on 2026-12-15: ALL E2E CHECKS PASSED (10/10).
- The Alertmanager receivers are intentionally empty placeholders, so no notification leaves the lab. Add email, chat or webhook integrations for real use.
