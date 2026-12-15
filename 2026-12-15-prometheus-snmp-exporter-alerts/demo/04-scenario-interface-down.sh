#!/usr/bin/env bash
set -euo pipefail

# Step 4: Live Failure Scenario 1 — InterfaceDown on eth1 (Pending -> Firing -> Resolved).
# Also confirms eth3 (Spare-Port-AdminDown) never triggers a false InterfaceDown alert.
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
        print("{} state={} severity={} ifName={} summary={}".format(
            name, a["state"], lbl.get("severity"), lbl.get("ifName"), ann.get("summary")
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

wait_am_alert() {
  local name="$1"
  local want_mode="$2"
  local timeout="${3:-60}"
  local elapsed=0
  while [ "${elapsed}" -lt "${timeout}" ]; do
    out="$(curl -fsS http://127.0.0.1:9093/api/v2/alerts | python3 -c '
import json, sys
name, mode = sys.argv[1], sys.argv[2]
alerts = [a for a in json.load(sys.stdin) if a["labels"].get("alertname") == name]
if mode == "absent":
    if not alerts:
        print("CLEARED")
        sys.exit(0)
    sys.exit(1)
for a in alerts:
    receivers = ",".join(r["name"] for r in a.get("receivers", []))
    print("{} status={} receiver={} ifName={}".format(
        name, a["status"]["state"], receivers, a["labels"].get("ifName")
    ))
    sys.exit(0)
sys.exit(1)
' "${name}" "${want_mode}" 2>/dev/null)" && {
      printf '  [Alertmanager +%ss] %s\n' "${elapsed}" "${out}"
      return 0
    }
    sleep 2
    elapsed=$((elapsed + 2))
  done
  printf 'ERROR: Timed out waiting for Alertmanager alert %s -> %s\n' "${name}" "${want_mode}" >&2
  return 1
}

show_run python3 sim/set-state.py interface eth1 down

printf '\nWatching Prometheus: InterfaceDown pending -> firing...\n'
wait_prom_alert InterfaceDown pending 45
wait_prom_alert InterfaceDown firing 45
wait_am_alert InterfaceDown present 45

printf '\nConfirming eth3 (admin_status=2) did NOT alert:\n'
curl -fsS http://127.0.0.1:9090/api/v1/alerts | python3 -c '
import json, sys
alerts = json.load(sys.stdin)["data"]["alerts"]
names = [(a["labels"].get("alertname"), a["labels"].get("ifName"), a["state"]) for a in alerts]
print("  Current alerts:", names)
assert all(n[1] != "eth3" for n in names), "eth3 should not alert!"
'

show_run python3 sim/set-state.py interface eth1 up

printf '\nWatching Prometheus & Alertmanager: InterfaceDown resolved...\n'
wait_prom_alert InterfaceDown absent 45
wait_am_alert InterfaceDown absent 45
