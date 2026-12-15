#!/usr/bin/env bash
set -euo pipefail

# Step 5: Live Failure Scenario 2 — InterfaceHighUtilization on eth0 (>80%) + Alertmanager Silence.
cd "$(dirname "${BASH_SOURCE[0]}")/.."

show_run() {
  printf '\n$ %s\n' "$*"
  "$@"
}

wait_prom_alert() {
  local name="$1"
  local want_state="$2"
  local timeout="${3:-90}"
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
        print("{} state={} severity={} ifName={} desc={}".format(
            name, a["state"], lbl.get("severity"), lbl.get("ifName"), ann.get("description")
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

wait_am_state() {
  local name="$1"
  local want_state="$2"
  local timeout="${3:-60}"
  local elapsed=0
  while [ "${elapsed}" -lt "${timeout}" ]; do
    out="$(curl -fsS http://127.0.0.1:9093/api/v2/alerts | python3 -c '
import json, sys
name, want = sys.argv[1], sys.argv[2]
alerts = [a for a in json.load(sys.stdin) if a["labels"].get("alertname") == name]
if want == "absent":
    if not alerts:
        print("CLEARED")
        sys.exit(0)
    sys.exit(1)
for a in alerts:
    if a["status"]["state"] == want:
        receivers = ",".join(r["name"] for r in a.get("receivers", []))
        silenced_by = ",".join(a["status"].get("silencedBy", []))
        print("{} status={} receiver={} silencedBy={}".format(
            name, a["status"]["state"], receivers, silenced_by
        ))
        sys.exit(0)
sys.exit(1)
' "${name}" "${want_state}" 2>/dev/null)" && {
      printf '  [Alertmanager +%ss] %s\n' "${elapsed}" "${out}"
      return 0
    }
    sleep 2
    elapsed=$((elapsed + 2))
  done
  printf 'ERROR: Timed out waiting for Alertmanager %s -> %s\n' "${name}" "${want_state}" >&2
  return 1
}

show_run python3 sim/set-state.py traffic eth0 920

printf '\nWatching Prometheus: InterfaceHighUtilization pending -> firing...\n'
wait_prom_alert InterfaceHighUtilization pending 75
wait_prom_alert InterfaceHighUtilization firing 45
wait_am_state InterfaceHighUtilization active 45

printf '\n$ POST http://127.0.0.1:9093/api/v2/silences (silence eth0 InterfaceHighUtilization for 10m)\n'
starts_at="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
ends_at="$(date -u -d '+10 minutes' +%Y-%m-%dT%H:%M:%SZ)"
silence_id="$(curl -fsS -X POST -H 'Content-Type: application/json' \
  http://127.0.0.1:9093/api/v2/silences \
  -d "{
    \"matchers\": [
      {\"name\": \"alertname\", \"value\": \"InterfaceHighUtilization\", \"isRegex\": false, \"isEqual\": true},
      {\"name\": \"ifName\", \"value\": \"eth0\", \"isRegex\": false, \"isEqual\": true},
      {\"name\": \"instance\", \"value\": \"edge-rtr1\", \"isRegex\": false, \"isEqual\": true}
    ],
    \"startsAt\": \"${starts_at}\",
    \"endsAt\": \"${ends_at}\",
    \"createdBy\": \"netops-lab\",
    \"comment\": \"Planned ISP-A capacity upgrade window\"
  }" | python3 -c 'import json, sys; print(json.load(sys.stdin)["silenceID"])')"
printf '  Created silenceID=%s\n' "${silence_id}"

wait_am_state InterfaceHighUtilization suppressed 30

show_run python3 sim/set-state.py traffic eth0 180

printf '\nWatching Prometheus & Alertmanager: InterfaceHighUtilization resolved...\n'
wait_prom_alert InterfaceHighUtilization absent 75
wait_am_state InterfaceHighUtilization absent 45

show_run curl -fsS -X DELETE "http://127.0.0.1:9093/api/v2/silence/${silence_id}"
printf '\n  Expired silence %s.\n' "${silence_id}"
