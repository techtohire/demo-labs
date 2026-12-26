# Suricata and Wazuh SOC alerting lab

[Companion architecture video](https://youtu.be/bB5bm3bG4CM) · [Suricata](https://suricata.io/) · [Wazuh](https://wazuh.com/) · [Upstream single-node files, v4.9.2](https://github.com/wazuh/wazuh-docker/tree/v4.9.2/single-node)

Suricata 7 reads offline packets and writes EVE JSON. The sensor's Wazuh 4.9.2 agent tails that file, enrolls on 1515 and forwards events on 1514 over the dedicated `suricata-wazuh-net` bridge. The manager decodes JSON and selects a child of 86601. Filebeat sends alerts over TLS to the single-node indexer. The dashboard uses the indexer and manager API. No packets from the PCAP are sent onto a live network.

## Start from Windows

Use x86-64 Ubuntu 24.04 under WSL 2 with Docker Engine and Compose v2 or newer, Python 3, OpenSSL, curl and jq. Allow several GB of free RAM and disk and internet access for the first build. Check that `sysctl vm.max_map_count` is at least 262144. Use only a disposable local lab with these public demo passwords.

Open PowerShell **in this README's directory** and enter the distro with `wsl -d Ubuntu-24.04`. All commands below run inside that shell. Verify that the project and network are unused and no listeners occupy the three ports. Stop if anything conflicts.

```bash
docker ps -a --filter label=com.docker.compose.project=suricata-wazuh-demo
docker network ls --filter name=suricata-wazuh
docker volume ls --filter name=suricata-wazuh
ss -ltn | grep -E ':(15500|15601|19200) '
```

Generate fresh keys before starting the stack. Keep the folder private, especially on Windows mounts where chmod may have limited effect. The CA signing key is discarded. Git ignores certs and generated captures. Run the certificate helper only while the stack is down.

```bash
chmod +x scripts/generate_certs.sh
./scripts/generate_certs.sh
python3 scripts/generate_attack_pcap.py
docker compose -p suricata-wazuh-demo up -d --build
```

For subsequent starts with unchanged images use `docker compose -p suricata-wazuh-demo up -d`. Keep this shell open for the following commands.

| Loopback URL | User | Public demo password |
|---|---|---|
| https://127.0.0.1:15601 | admin | SecretPassword |
| https://127.0.0.1:19200 | admin | SecretPassword |
| https://127.0.0.1:15500 | wazuh-wui | MyS3cr37P450r.*- |

The dashboard service uses kibanaserver / kibanaserver internally. Allow the local certificate warning for this dashboard only. The API has its own self-signed certificate.

## Check readiness

Wait for green health, an Active sensor, and successful login and home responses (200). Retry during startup. The API check discards the token.

```bash
d(){ docker compose -p suricata-wazuh-demo "$@"; }
s(){ d exec -T suricata-sensor "$@"; }
m(){ d exec -T wazuh.manager "$@"; }
replay(){ s suricata -c /etc/suricata/suricata.yaml -S /etc/suricata/local.rules -r /pcaps/$1.pcap -l /var/log/suricata; }
eve(){ s jq -r 'if .alert then .alert.signature_id else .event_type end' /var/log/suricata/eve.json | sort | uniq -c; }
idx(){ curl --cacert certs/root-ca.pem -sS -u admin:SecretPassword https://127.0.0.1:19200/"$@"; }

d ps
idx _cluster/health | jq .status
m /var/ossec/bin/agent_control -l
dash=https://127.0.0.1:15601
jar=$(mktemp)
curl -sS --cacert certs/root-ca.pem -c "$jar" -w ' login=%{http_code}\n' "$dash/auth/login" -H 'osd-xsrf: true' -H 'Content-Type: application/json' -d '{"username":"admin","password":"SecretPassword"}' | tail -c 65
curl -sS --cacert certs/root-ca.pem -b "$jar" -o /dev/null -w 'home=%{http_code}\n' "$dash/app/wz-home"
rm -f "$jar"
curl -ksS -u 'wazuh-wui:MyS3cr37P450r.*-' -X POST https://127.0.0.1:15500/security/user/authenticate -o /dev/null -w 'api=%{http_code}\n'
```

## Record the replay

Regenerate both files immediately before recording for current UTC timestamps. The generator uses TEST-NET sources and lab-only destinations. It builds TCP sessions, unanswered SYN probes and UDP DNS questions. The scan signature counts SYNs and does not verify unique ports. The TLS exchange uses the generated test certificate.

```bash
python3 scripts/generate_attack_pcap.py
replay attack_lab
eve
```

Expect three of each SID plus HTTP, DNS, TLS and flow records. After a few seconds, open Threat Hunting in the dashboard, select Last 15 minutes, filter by `agent.name: "suricata-sensor"` and refresh.

| Suricata SID | Detection | Wazuh rule | Level | MITRE ATT&CK |
|---|---|---|---|---|
| 1000001 | SQL injection | 100101 | 12 | T1190 |
| 1000002 | SYN scan | 100103 | 8 | T1046 |
| 1000003 | C2 DNS | 100102 | 10 | T1071.004 |
| 1000004 | HTTP beacon | 100104 | 10 | T1071.001 |
| 1000005 | TLS SNI | 100104 | 10 | T1071.001 |

Compare manager alerts with indexed documents. Repeat if Filebeat is still catching up.

```bash
m cat /var/ossec/logs/alerts/alerts.json | jq -r 'select(.data.alert)|[.rule.id,.rule.level,.data.alert.signature_id,.rule.mitre.id[0]]|@tsv' | sort | uniq -c
idx 'wazuh-alerts-*/_search?size=50' -H 'Content-Type: application/json' -d '{"query":{"term":{"agent.name":"suricata-sensor"}}}' | jq -r '.hits.hits[]._source|select(.data.alert)|[.rule.id,.data.alert.signature_id,.rule.mitre.id[0]]|@tsv' | sort | uniq -c
s cat /var/ossec/logs/active-responses.log /var/log/suricata/blocked_ips.txt
```

## Active Response close-up

The first replay already triggers a 60-second response. Wait for deletion before replaying the focused capture. Wazuh deduplicates active keys. The default unprivileged sensor records state in a file only. If granted NET_ADMIN, the script also attempts an INPUT rule inside the sensor. Offline replay bypasses network filtering. The agent ignores automatic restarts on shared config changes so logging continues during the recording.

```bash
until s test ! -s /var/log/suricata/blocked_ips.txt; do sleep 2; done
replay sqli_trigger
sleep 6
s tail -4 /var/ossec/logs/active-responses.log
s cat /var/log/suricata/blocked_ips.txt
```

Look for `add 198.51.100.23 mode=file-only`, followed about a minute later by delete and an empty list.

## Verify the stock decoder and rule chain

[Stock 4.9.2 rules](https://github.com/wazuh/wazuh/blob/v4.9.2/ruleset/rules/0475-suricata_rules.xml) 86600 and 86602 through 86604 are level zero. They appear in logtest and are suppressed in alerts.json. Custom children replace 86601 in matching alerts. For an optional control, replay one request with an unmapped SID in a temporary sensor-only rule. This adds a real 86601 alert without changing the five lab rules.

```bash
s sh -c 'sed -n "1s/1000001/1099999/p" /etc/suricata/local.rules >/tmp/control.rules && suricata -c /etc/suricata/suricata.yaml -S /tmp/control.rules -r /pcaps/sqli_trigger.pcap -l /var/log/suricata' 2>&1 | tail -1
s cat /var/log/suricata/eve.json | jq -cs 'unique_by(.alert.signature_id // .event_type)[]' | m /var/ossec/bin/wazuh-logtest 2>&1 | grep -E '^\s+(id|mitre.id):'
sleep 6
m grep -o '"id":"86601"' /var/ossec/logs/alerts/alerts.json
```

## Always tear down after testing

```bash
docker compose -p suricata-wazuh-demo down -v --remove-orphans
docker ps -a --filter label=com.docker.compose.project=suricata-wazuh-demo
docker network ls --filter name=suricata-wazuh
docker volume ls --filter name=suricata-wazuh
```

The three lists should have no rows. Images remain cached. Remove generated keys from the private certs directory before distributing the folder. The Compose and Wazuh configuration files are adapted from the linked Wazuh single-node release (GPLv2).

## Smoke test on 2026-12-26 UTC

With a fresh project, Suricata 7.0.3 and agent 4.9.2-1 processed 123 frames in the main capture and eight in the focused capture. IPv4 and transport checksums passed for every frame. The sensor enrolled as Active. The indexer was green. The dashboard login returned HTTP 200 from Windows and WSL. The authenticated dashboard home and manager API authentication returned 200 from WSL.

The main replay produced 15 custom alerts with the mappings above. The control added one 86601 alert and the focused replay added one 100101 alert. All 17 appeared in both alerts.json and the indexer. Logtest returned all five built-in IDs and all four custom IDs. The sensor logged add at 02:25:51 UTC, delete at 02:26:52 and a fresh add at 02:26:57 for 198.51.100.23. File-only mode was verified. Teardown left zero demo containers, networks or volumes.
