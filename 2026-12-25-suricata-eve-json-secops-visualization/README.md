# Suricata SecOps Overview

[Part 1 video](https://youtu.be/A6sAjVaQLkw) · [Part 1 lab](https://github.com/techtohire/demo-labs/tree/main/2026-12-25-suricata-eve-alert-pipeline)

Suricata reads an offline Ethernet capture and writes JSON lines to the shared
`suricata-logs` volume. EveBox indexes that file in SQLite for alert triage.
Promtail tails the same file, uses EVE timestamps, and adds event type and
severity as labels. Grafana queries Loki for the last hour. IP addresses and
signatures are extracted at query time.

The generator opens no network connections. It uses five TEST-NET clients,
fictional servers in 10.20.30.0/24 and reserved domain names. The SYN rule
counts bursts per source and can also match repeated connections to one port.
TLS traffic includes hello messages for SNI inspection.

## Before recording

Use PowerShell in this folder with WSL Ubuntu-24.04, Python 3, curl, Docker
Engine and Compose v2 or later available inside that distribution. Allow time
for the first image pull. Reserve project name `secops-eve-demo` and loopback
ports 13100, 13000 and 15636 exclusively for this lab. Use a trusted local
machine. Grafana grants anonymous admin access and EveBox disables login and
TLS. Keep the loopback bindings in place.

## Start and replay once

Regenerate the capture immediately before each new session. Its 750 packets
span the preceding ten minutes. Wait for Loki to print `ready`, Grafana to
report database status `ok` and EveBox to return HTTP 200.

```powershell
wsl -d Ubuntu-24.04 -- python3 scripts/generate_attack_pcap.py
wsl -d Ubuntu-24.04 -- docker compose -p secops-eve-demo up -d
wsl -d Ubuntu-24.04 -- curl --retry 30 --retry-connrefused --retry-delay 2 -fsS 127.0.0.1:13100/ready
wsl -d Ubuntu-24.04 -- curl -fsS 127.0.0.1:13000/api/health
wsl -d Ubuntu-24.04 -- curl -fsS -o /dev/null -w '%{http_code}' 127.0.0.1:15636
```

Loki may briefly return HTTP 503 while starting. Open the
[Grafana dashboard](http://127.0.0.1:13000/d/suricata-secops/suricata-secops-overview)
and [EveBox](http://127.0.0.1:15636/), then run the replay.

```powershell
wsl -d Ubuntu-24.04 -- docker compose -p secops-eve-demo exec -T suricata suricata --runmode single -c /etc/suricata/suricata.yaml -r /pcaps/attack_lab.pcap -l /var/log/suricata
```

Keep the explicit log directory. Suricata exits after processing the file.
The service stays running for inspection. Grafana refreshes every ten seconds.
Refresh EveBox after ingestion.

## Verify

```powershell
$events = wsl -d Ubuntu-24.04 -- docker compose -p secops-eve-demo exec -T suricata cat /var/log/suricata/eve.json | ConvertFrom-Json
$events | Group-Object event_type | Select-Object Name,Count
$events.alert | Group-Object signature_id | Select-Object Name,Count
wsl -d Ubuntu-24.04 -- python3 scripts/verify.py
```

The check fetches the provisioned dashboard, runs its nine LogQL expressions
against Loki and checks the EveBox alerts API. Allow a few seconds for indexing.
A single fresh run produces 388 events including 55 alerts, 43 at priority 1,
from five distinct alert sources. The other events comprise 66 DNS records,
50 HTTP transactions, 25 TLS sessions and 192 flows.

| SID | Detection | Alerts |
| --- | --- | ---: |
| 1000001 | SQL injection in URI | 20 |
| 1000002 | SYN burst | 7 |
| 1000003 | Suspicious DNS | 13 |
| 1000004 | Beacon user agent | 10 |
| 1000005 | Suspicious SNI | 5 |

## Tear down after every run

This removes the demo containers, dedicated bridge and project volumes,
including the SQLite database and EVE file. The local capture remains.
Start fresh before repeating the replay to avoid duplicate events.

```powershell
wsl -d Ubuntu-24.04 -- docker compose -p secops-eve-demo down -v --remove-orphans
```

## Upstream projects

[Suricata](https://suricata.io/) · [EveBox](https://evebox.org/) ·
[Loki](https://grafana.com/oss/loki/) ·
[Promtail](https://grafana.com/docs/loki/latest/send-data/promtail/) ·
[Grafana](https://grafana.com/oss/grafana/)
