#!/usr/bin/env bash
set -euo pipefail

# Step 3: Start the full stack, verify 127.0.0.1-only bindings, inspect /snmp output, and query PromQL baselines.
cd "$(dirname "${BASH_SOURCE[0]}")/.."

show_run() {
  printf '\n$ %s\n' "$*"
  "$@"
}

show_run docker compose up -d --build --force-recreate snmp-exporter
show_run docker compose up -d --build

printf '\nWaiting for all services to become healthy...\n'
for svc in snmp-sim snmp-exporter alertmanager prometheus; do
  for _ in $(seq 1 40); do
    cid="$(docker compose ps -q "${svc}")"
    status="$(docker inspect -f '{{.State.Health.Status}}' "${cid}" 2>/dev/null || echo starting)"
    if [ "${status}" = "healthy" ]; then
      break
    fi
    sleep 1
  done
done

show_run docker compose ps

printf '\n$ ss -lntu | grep -E ":(9090|9093|9116|1161)\\b"\n'
ss -lntu | grep -E ':(9090|9093|9116|1161)\b'

show_run curl -fsS http://127.0.0.1:9090/-/ready
printf '\n'
show_run curl -fsS http://127.0.0.1:9093/-/ready
printf '\n'

printf '\n$ curl -sL -o /dev/null -w "Prometheus UI HTTP %%{http_code}\\n" http://127.0.0.1:9090/\n'
curl -sL -o /dev/null -w 'Prometheus UI HTTP %{http_code}\n' http://127.0.0.1:9090/

printf '\n$ curl -sL -o /dev/null -w "Alertmanager UI HTTP %%{http_code}\\n" http://127.0.0.1:9093/\n'
curl -sL -o /dev/null -w 'Alertmanager UI HTTP %{http_code}\n' http://127.0.0.1:9093/

printf '\n$ curl -fsS "http://127.0.0.1:9116/snmp?target=edge-rtr1:1161&module=edge_router&auth=public_v2" | grep -E "^(ifAdminStatus|ifOperStatus|ifHighSpeed|ifHCInOctets|bgpPeerState|bgpPeerRemoteAs|bgpPeerFsmEstablishedTime)"\n'
curl -fsS 'http://127.0.0.1:9116/snmp?target=edge-rtr1:1161&module=edge_router&auth=public_v2' \
  | grep -E '^(ifAdminStatus|ifOperStatus|ifHighSpeed|ifHCInOctets|bgpPeerState|bgpPeerRemoteAs|bgpPeerFsmEstablishedTime)'

printf '\nWaiting for Prometheus to collect a full 30s scrape window (6 samples) for rate()...\n'
for _ in $(seq 1 30); do
  samples="$(curl -fsSG --data-urlencode 'query=count_over_time(ifHCInOctets{instance="edge-rtr1",ifName="eth0"}[30s])' \
    http://127.0.0.1:9090/api/v1/query \
    | python3 -c 'import json, sys; r = json.load(sys.stdin)["data"]["result"]; print(int(r[0]["value"][1]) if r else 0)')"
  if [ "${samples}" -ge 6 ]; then
    printf '  Collected %s samples in 30s window.\n' "${samples}"
    break
  fi
  sleep 2
done

prom_query() {
  local expr="$1"
  printf '\n$ promql: %s\n' "${expr}"
  curl -fsSG --data-urlencode "query=${expr}" http://127.0.0.1:9090/api/v1/query \
    | python3 -c '
import json, sys
data = json.load(sys.stdin)
for r in data["data"]["result"]:
    m = r["metric"]
    val = r["value"][1]
    labels = ", ".join(f"{k}={v}" for k, v in sorted(m.items()) if k in ("instance", "ifName", "ifAlias", "bgpPeerRemoteAddr"))
    print(f"  {labels} => {val}")
'
}

prom_query 'ifOperStatus'
prom_query 'round((rate(ifHCInOctets[30s]) * 8) / (ifHighSpeed * 1000000) * 100, 0.1)'
prom_query 'bgpPeerState'

printf '\n$ curl -fsS http://127.0.0.1:9090/api/v1/alerts (baseline active alerts)\n'
curl -fsS http://127.0.0.1:9090/api/v1/alerts | python3 -c '
import json, sys
alerts = json.load(sys.stdin)["data"]["alerts"]
print(f"Active alerts: {len(alerts)}")
'
