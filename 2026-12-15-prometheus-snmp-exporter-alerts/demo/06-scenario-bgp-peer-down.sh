#!/usr/bin/env bash
set -euo pipefail

# Step 6: Live Failure Scenario 3 — BGPPeerDown (198.51.100.2) + Alertmanager grouping on edge-rtr1.
cd "$(dirname "${BASH_SOURCE[0]}")/.."

show_run() {
  printf '\n$ %s\n' "$*"
  "$@"
}

wait_prom_alert() {
  local name="$1"
  local want_state="$2"
  local timeout="${3:-60}"
  local elapsed=0
  while [ "${elapsed}" -lt "${timeout}" ]; do
    out="$(curl -fsS http://127.0.0.1:9090/api/v1/alerts | python3 -c '
import json, sys
name, want = sys.argv[1], sys.argv[2]
alerts = [a for a in json.load(sys.stdin)["data"]["alerts"] if a["labels"].get("alertname") == name]
if want == "absent":
    if not alerts:
        print("RESOLVED")
        sys.exit(0)
    sys.exit(1)
for a in alerts:
    if a["state"] == want:
        lbl = a["labels"]
        ann = a["annotations"]
        print("{} state={} severity={} peer={} summary={}".format(
            name, a["state"], lbl.get("severity"), lbl.get("bgpPeerRemoteAddr", "-"), ann.get("summary")
        ))
        sys.exit(0)
sys.exit(1)
' "${name}" "${want_state}" 2>/dev/null)" && {
      printf '  [Prometheus +%ss] %s\n' "${elapsed}" "${out}"
      return 0
    }
    sleep 2
    elapsed=$((elapsed + 2))
  done
  printf 'ERROR: Timed out waiting for Prometheus alert %s -> %s\n' "${name}" "${want_state}" >&2
  return 1
}

# Drop BGP peer 198.51.100.2 and also drop eth1 so two critical alerts on edge-rtr1 group together.
show_run python3 sim/set-state.py bgp 198.51.100.2 down
show_run python3 sim/set-state.py interface eth1 down

printf '\nWatching Prometheus: BGPPeerDown and InterfaceDown pending -> firing...\n'
wait_prom_alert BGPPeerDown pending 45
wait_prom_alert BGPPeerDown firing 45
wait_prom_alert InterfaceDown firing 45

printf '\nWaiting for Alertmanager critical group on edge-rtr1...\n'
elapsed=0
while [ "${elapsed}" -lt 45 ]; do
  group_out="$(curl -fsS http://127.0.0.1:9093/api/v2/alerts/groups | python3 -c '
import json, sys
groups = json.load(sys.stdin)
for g in groups:
    lbls = g.get("labels", {})
    rcv = g.get("receiver", {}).get("name")
    names = sorted(a["labels"].get("alertname") for a in g.get("alerts", []))
    if lbls.get("instance") == "edge-rtr1" and lbls.get("severity") == "critical" and len(names) >= 2:
        print("receiver={} group_labels={} alerts={}".format(rcv, lbls, names))
        sys.exit(0)
sys.exit(1)
' 2>/dev/null)" && {
    printf '  [Alertmanager +%ss] %s\n' "${elapsed}" "${group_out}"
    break
  }
  sleep 2
  elapsed=$((elapsed + 2))
done

if [ "${elapsed}" -ge 45 ]; then
  printf 'ERROR: Timed out waiting for grouped critical alerts in Alertmanager\n' >&2
  exit 1
fi

show_run python3 sim/set-state.py bgp 198.51.100.2 up
show_run python3 sim/set-state.py interface eth1 up

printf '\nWatching Prometheus: BGPPeerDown and InterfaceDown resolved...\n'
wait_prom_alert BGPPeerDown absent 45
wait_prom_alert InterfaceDown absent 45

show_run python3 sim/set-state.py show
