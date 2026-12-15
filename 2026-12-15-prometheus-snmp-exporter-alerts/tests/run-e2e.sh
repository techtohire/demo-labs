#!/usr/bin/env bash
set -euo pipefail

# End-to-end verification suite for the Prometheus SNMP Exporter + Alertmanager lab.
# Runs live inside ~/snmp-lab on the Ubuntu lab VM against official containers.

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LAB_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${LAB_DIR}"

PROM_URL="http://127.0.0.1:9090"
AM_URL="http://127.0.0.1:9093"
EXPORTER_URL="http://127.0.0.1:9116"

PASS_COUNT=0
CREATED_SILENCE_ID=""

log() {
  printf '[%s] %s\n' "$(date -u +%H:%M:%S)" "$*"
}

section() {
  printf '\n========================================================================\n'
  printf 'STEP %s\n' "$*"
  printf '========================================================================\n'
}

pass() {
  PASS_COUNT=$((PASS_COUNT + 1))
  log "PASS: $*"
}

fail() {
  log "FAIL: $*" >&2
  exit 1
}

cleanup_on_error() {
  local rc=$?
  if [[ $rc -ne 0 ]]; then
    log "Test failed (exit ${rc}); restoring baseline router state and expiring any active test silence..." >&2
    if [[ -n "${CREATED_SILENCE_ID}" ]]; then
      curl -fsS -X DELETE "${AM_URL}/api/v2/silence/${CREATED_SILENCE_ID}" >/dev/null 2>&1 || true
    fi
    python3 sim/set-state.py reset >/dev/null 2>&1 || true
  fi
}
trap cleanup_on_error EXIT

wait_for_prom_alert_state() {
  local alertname="$1"
  local match_key="$2"
  local match_val="$3"
  local want_state="$4"   # pending | firing | absent
  local timeout="${5:-90}"
  local start elapsed current

  start=$(date +%s)
  while true; do
    current="$(curl -fsS "${PROM_URL}/api/v1/alerts" | jq -r \
      --arg a "${alertname}" --arg k "${match_key}" --arg v "${match_val}" \
      '[.data.alerts[] | select(.labels.alertname == $a and .labels[$k] == $v) | .state] | .[0] // "absent"')"

    if [[ "${current}" == "${want_state}" ]]; then
      elapsed=$(( $(date +%s) - start ))
      log "Prometheus alert ${alertname}{${match_key}=\"${match_val}\"} reached state='${want_state}' in ${elapsed}s"
      return 0
    fi

    elapsed=$(( $(date +%s) - start ))
    if (( elapsed >= timeout )); then
      log "Current Prometheus alerts:" >&2
      curl -fsS "${PROM_URL}/api/v1/alerts" | jq . >&2 || true
      fail "Timed out after ${timeout}s waiting for Prometheus ${alertname}{${match_key}=\"${match_val}\"} == ${want_state} (last='${current}')"
    fi
    sleep 2
  done
}

wait_for_am_alert() {
  local alertname="$1"
  local match_key="$2"
  local match_val="$3"
  local want_state="$4"   # active | suppressed | absent
  local want_receiver="${5:-}"
  local timeout="${6:-60}"
  local start elapsed info state receivers

  start=$(date +%s)
  while true; do
    info="$(curl -fsS "${AM_URL}/api/v2/alerts" | jq -c \
      --arg a "${alertname}" --arg k "${match_key}" --arg v "${match_val}" \
      '[.[] | select(.labels.alertname == $a and .labels[$k] == $v)] | .[0] // empty')"

    if [[ "${want_state}" == "absent" ]]; then
      if [[ -z "${info}" ]]; then
        elapsed=$(( $(date +%s) - start ))
        log "Alertmanager alert ${alertname}{${match_key}=\"${match_val}\"} cleared in ${elapsed}s"
        return 0
      fi
    elif [[ -n "${info}" ]]; then
      state="$(printf '%s' "${info}" | jq -r '.status.state')"
      receivers="$(printf '%s' "${info}" | jq -r '[.receivers[].name] | join(",")')"
      if [[ "${state}" == "${want_state}" ]] && { [[ -z "${want_receiver}" ]] || [[ ",${receivers}," == *",${want_receiver},"* ]]; }; then
        elapsed=$(( $(date +%s) - start ))
        log "Alertmanager alert ${alertname}{${match_key}=\"${match_val}\"} state='${state}' receivers='${receivers}' in ${elapsed}s"
        return 0
      fi
    fi

    elapsed=$(( $(date +%s) - start ))
    if (( elapsed >= timeout )); then
      log "Current Alertmanager alerts:" >&2
      curl -fsS "${AM_URL}/api/v2/alerts" | jq . >&2 || true
      fail "Timed out after ${timeout}s waiting for Alertmanager ${alertname}{${match_key}=\"${match_val}\"} state='${want_state}' receiver='${want_receiver}'"
    fi
    sleep 2
  done
}

wait_for_healthy() {
  local timeout="${1:-90}"
  local start elapsed statuses svc
  local required=(snmp-sim snmp-exporter alertmanager prometheus)

  start=$(date +%s)
  while true; do
    local all_ok=1
    for svc in "${required[@]}"; do
      local cid health
      cid="$(docker compose ps -q "${svc}")"
      if [[ -z "${cid}" ]]; then
        all_ok=0
        break
      fi
      health="$(docker inspect -f '{{if .State.Health}}{{.State.Health.Status}}{{else}}{{.State.Status}}{{end}}' "${cid}")"
      if [[ "${health}" != "healthy" ]]; then
        all_ok=0
        break
      fi
    done

    if (( all_ok == 1 )); then
      elapsed=$(( $(date +%s) - start ))
      log "All 4 services healthy in ${elapsed}s"
      return 0
    fi

    elapsed=$(( $(date +%s) - start ))
    if (( elapsed >= timeout )); then
      docker compose ps >&2
      fail "Timed out after ${timeout}s waiting for services to become healthy"
    fi
    sleep 2
  done
}

# ========================================================================
# a) Fetch RFC MIBs & generate snmp_exporter/snmp.yml
# ========================================================================
section "1/10: Fetch RFC MIBs and generate snmp_exporter/snmp.yml"

chmod +x generator/fetch-mibs.sh
./generator/fetch-mibs.sh

mkdir -p snmp_exporter
rm -f snmp_exporter/snmp.yml

LOCAL_UID="$(id -u)" LOCAL_GID="$(id -g)" \
  docker compose --profile tools run --rm -T snmp-generator

[[ -s snmp_exporter/snmp.yml ]] || fail "snmp_exporter/snmp.yml was not generated or is empty"
grep -q 'edge_router:' snmp_exporter/snmp.yml || fail "edge_router module missing in snmp_exporter/snmp.yml"
grep -q 'public_v2:' snmp_exporter/snmp.yml || fail "public_v2 auth missing in snmp_exporter/snmp.yml"

docker run --rm \
  -v "${LAB_DIR}/snmp_exporter/snmp.yml:/etc/snmp_exporter/snmp.yml:ro" \
  prom/snmp-exporter:v0.31.0 \
  --config.file=/etc/snmp_exporter/snmp.yml --dry-run

pass "MIBs fetched, snmp_exporter/snmp.yml generated and dry-run verified"

# ========================================================================
# b) Validate Prometheus & Alertmanager configurations
# ========================================================================
section "2/10: Validate configs with promtool and amtool"

docker run --rm --entrypoint promtool \
  -v "${LAB_DIR}/prometheus/prometheus.yml:/etc/prometheus/prometheus.yml:ro" \
  -v "${LAB_DIR}/prometheus/rules:/etc/prometheus/rules:ro" \
  prom/prometheus:v3.17.0 \
  check config /etc/prometheus/prometheus.yml

docker run --rm --entrypoint promtool \
  -v "${LAB_DIR}/prometheus/rules:/etc/prometheus/rules:ro" \
  prom/prometheus:v3.17.0 \
  check rules /etc/prometheus/rules/network-alerts.yml

docker run --rm --entrypoint amtool \
  -v "${LAB_DIR}/alertmanager/alertmanager.yml:/etc/alertmanager/alertmanager.yml:ro" \
  prom/alertmanager:v0.35.1 \
  check-config /etc/alertmanager/alertmanager.yml

pass "promtool check config, promtool check rules, and amtool check-config all passed"

# ========================================================================
# c) Reset state, build & start stack, wait healthy, verify 127.0.0.1 bindings
# ========================================================================
section "3/10: Build & start stack, verify health and 127.0.0.1-only port bindings"

python3 sim/set-state.py reset
docker compose up -d --build --force-recreate snmp-exporter
docker compose up -d --build
wait_for_healthy 90

docker compose ps

# Verify loopback-only bindings via ss
SS_OUT="$(ss -lntu | grep -E ':(9090|9093|9116|1161)\b' || true)"
log "Socket bindings:"
printf '%s\n' "${SS_OUT}"

for port in 9090 9093 9116 1161; do
  if ! printf '%s\n' "${SS_OUT}" | grep -qE "127\.0\.0\.1:${port}\b"; then
    fail "Port ${port} is not bound to 127.0.0.1"
  fi
  if printf '%s\n' "${SS_OUT}" | grep -E "(0\.0\.0\.0|\*|\[::\]):${port}\b" >/dev/null; then
    fail "Port ${port} is bound on a non-loopback address!"
  fi
done

curl -fsS "${PROM_URL}/-/ready" >/dev/null || fail "Prometheus /-/ready failed"
curl -fsS "${AM_URL}/-/ready" >/dev/null || fail "Alertmanager /-/ready failed"
[[ "$(curl -sL -o /dev/null -w '%{http_code}' "${PROM_URL}/")" == "200" ]] || fail "Prometheus UI did not return HTTP 200"
[[ "$(curl -sL -o /dev/null -w '%{http_code}' "${AM_URL}/")" == "200" ]] || fail "Alertmanager UI did not return HTTP 200"

pass "All 4 containers healthy, ports 9090/9093/9116/1161 bound to 127.0.0.1 only, UIs return HTTP 200"

# ========================================================================
# d) snmpwalk live simulator (IF-MIB & BGP4-MIB)
# ========================================================================
section "4/10: Walk live SNMP simulator on 127.0.0.1:1161 (IF-MIB & BGP4-MIB)"

SYS_WALK="$(docker compose exec -T snmp-sim snmpwalk -v2c -c public -On 127.0.0.1:1161 1.3.6.1.2.1.1)"
printf '%s\n' "${SYS_WALK}"
printf '%s\n' "${SYS_WALK}" | grep -q 'edge-rtr1' || fail "sysName edge-rtr1 missing from snmpwalk"

IF_WALK="$(docker compose exec -T snmp-sim snmpwalk -v2c -c public -On 127.0.0.1:1161 1.3.6.1.2.1.31.1.1.1)"
printf '%s\n' "${IF_WALK}" | awk 'NR<=25'
printf '%s\n' "${IF_WALK}" | grep -q 'eth0' || fail "eth0 missing from IF-MIB walk"
printf '%s\n' "${IF_WALK}" | grep -q 'Transit-ISP-A' || fail "ifAlias Transit-ISP-A missing from IF-MIB walk"
printf '%s\n' "${IF_WALK}" | grep -q 'Counter64' || fail "Counter64 ifHCInOctets missing from IF-MIB walk"

BGP_WALK="$(docker compose exec -T snmp-sim snmpbulkwalk -v2c -c public -On 127.0.0.1:1161 1.3.6.1.2.1.15.3.1)"
printf '%s\n' "${BGP_WALK}"
printf '%s\n' "${BGP_WALK}" | grep -q '198.51.100.2' || fail "BGP peer 198.51.100.2 missing from BGP4-MIB walk"
printf '%s\n' "${BGP_WALK}" | grep -q '203.0.113.2' || fail "BGP peer 203.0.113.2 missing from BGP4-MIB walk"
printf '%s\n' "${BGP_WALK}" | grep -q '64512' || fail "BGP remote AS 64512 missing from BGP4-MIB walk"

pass "snmpwalk/snmpbulkwalk returned System, IF-MIB (with Counter64), and BGP4-MIB data"

# ========================================================================
# e) Scrape snmp_exporter /snmp endpoint & verify labels
# ========================================================================
section "5/10: Verify snmp_exporter /snmp scrape metrics and labels"

SNMP_METRICS="$(curl -fsS "${EXPORTER_URL}/snmp?target=edge-rtr1:1161&module=edge_router&auth=public_v2")"
printf '%s\n' "${SNMP_METRICS}" | grep -E '^(ifOperStatus|ifAdminStatus|ifHCInOctets|ifHighSpeed|bgpPeerState|bgpPeerRemoteAs|bgpPeerFsmEstablishedTime)\{'

for metric in ifOperStatus ifAdminStatus ifHCInOctets ifHighSpeed; do
  printf '%s\n' "${SNMP_METRICS}" | grep -E "^${metric}\{" | grep -q 'ifName="eth0"' \
    || fail "Exporter metric ${metric} missing ifName=\"eth0\""
  printf '%s\n' "${SNMP_METRICS}" | grep -E "^${metric}\{" | grep -q 'ifAlias="Transit-ISP-A' \
    || fail "Exporter metric ${metric} missing ifAlias=\"Transit-ISP-A...\""
done

for metric in bgpPeerState bgpPeerRemoteAs bgpPeerFsmEstablishedTime; do
  printf '%s\n' "${SNMP_METRICS}" | grep -qE "^${metric}\{.*bgpPeerRemoteAddr=\"198\.51\.100\.2\"" \
    || fail "Exporter metric ${metric} missing bgpPeerRemoteAddr label for 198.51.100.2"
done

pass "snmp_exporter exposes IF-MIB and BGP4-MIB metrics with ifName, ifAlias, and bgpPeerRemoteAddr labels"

# ========================================================================
# f) Baseline PromQL verification (and eth3 admin-down check)
# ========================================================================
section "6/10: Verify baseline PromQL queries and zero alerts"

# Wait until Prometheus has a full 30s window of scrapes (>= 6 samples at 5s interval)
# so rate(ifHCInOctets[30s]) reflects steady-state utilization even on a cold TSDB.
log "Waiting for Prometheus to collect a full 30s window of baseline scrapes..."
start=$(date +%s)
while true; do
  sample_count="$(curl -fsS -G "${PROM_URL}/api/v1/query" \
    --data-urlencode 'query=count_over_time(ifHCInOctets{instance="edge-rtr1",ifName="eth0"}[30s])' \
    | jq -r '.data.result[0].value[1] // "0"')"
  if [[ "${sample_count}" -ge 6 ]]; then
    log "Collected ${sample_count} samples in 30s window ($(( $(date +%s) - start ))s)"
    break
  fi
  if (( $(date +%s) - start >= 60 )); then
    fail "Timed out waiting for 6 baseline scrapes in 30s window (got ${sample_count})"
  fi
  sleep 2
done

# Ensure no stale alerts exist from any previous run
wait_for_prom_alert_state "InterfaceDown" "ifName" "eth1" "absent" 30
wait_for_prom_alert_state "InterfaceHighUtilization" "ifName" "eth0" "absent" 30
wait_for_prom_alert_state "BGPPeerDown" "bgpPeerRemoteAddr" "198.51.100.2" "absent" 30

# Expire any leftover silences before baseline checks
for sid in $(curl -fsS "${AM_URL}/api/v2/silences" | jq -r '.[] | select(.status.state == "active") | .id'); do
  curl -fsS -X DELETE "${AM_URL}/api/v2/silence/${sid}" >/dev/null
done

# Verify baseline ifAdminStatus / ifOperStatus
ETH0_OPER="$(curl -fsS -G "${PROM_URL}/api/v1/query" --data-urlencode 'query=ifOperStatus{instance="edge-rtr1",ifName="eth0"}' | jq -r '.data.result[0].value[1]')"
ETH1_OPER="$(curl -fsS -G "${PROM_URL}/api/v1/query" --data-urlencode 'query=ifOperStatus{instance="edge-rtr1",ifName="eth1"}' | jq -r '.data.result[0].value[1]')"
ETH3_ADMIN="$(curl -fsS -G "${PROM_URL}/api/v1/query" --data-urlencode 'query=ifAdminStatus{instance="edge-rtr1",ifName="eth3"}' | jq -r '.data.result[0].value[1]')"
ETH3_OPER="$(curl -fsS -G "${PROM_URL}/api/v1/query" --data-urlencode 'query=ifOperStatus{instance="edge-rtr1",ifName="eth3"}' | jq -r '.data.result[0].value[1]')"
[[ "${ETH0_OPER}" == "1" ]] || fail "Expected eth0 ifOperStatus=1, got ${ETH0_OPER}"
[[ "${ETH1_OPER}" == "1" ]] || fail "Expected eth1 ifOperStatus=1, got ${ETH1_OPER}"
[[ "${ETH3_ADMIN}" == "2" && "${ETH3_OPER}" == "2" ]] || fail "Expected eth3 admin=2/oper=2, got ${ETH3_ADMIN}/${ETH3_OPER}"

# Verify utilization % is healthy (< 80%) and print values
UTIL_JSON="$(curl -fsS -G "${PROM_URL}/api/v1/query" --data-urlencode 'query=(rate(ifHCInOctets[30s]) * 8) / (ifHighSpeed * 1000000) * 100')"
log "Baseline interface inbound utilization (%):"
printf '%s\n' "${UTIL_JSON}" | jq -r '.data.result[] | "  \(.metric.ifName) (\(.metric.ifAlias)): \(.value[1] | tonumber | .*10 | round / 10)%"'

ETH0_UTIL="$(printf '%s\n' "${UTIL_JSON}" | jq -r '.data.result[] | select(.metric.ifName == "eth0") | .value[1]')"
python3 -c "import sys; v=float(sys.argv[1]); assert 10.0 <= v <= 30.0, f'Unexpected eth0 baseline util {v}%'" "${ETH0_UTIL}"

# Verify BGP peers == 6
BGP_UP_COUNT="$(curl -fsS -G "${PROM_URL}/api/v1/query" --data-urlencode 'query=bgpPeerState{instance="edge-rtr1"} == 6' | jq '.data.result | length')"
[[ "${BGP_UP_COUNT}" == "2" ]] || fail "Expected 2 established BGP peers (state==6), got ${BGP_UP_COUNT}"

# Verify zero active alerts (proving eth3 admin-down does NOT trigger InterfaceDown)
ALERT_COUNT="$(curl -fsS "${PROM_URL}/api/v1/alerts" | jq '.data.alerts | length')"
[[ "${ALERT_COUNT}" == "0" ]] || fail "Expected 0 baseline alerts, got ${ALERT_COUNT}"

pass "Baseline PromQL healthy: interfaces up, eth3 admin-down silent, util ~18% on eth0, 2 BGP peers established, 0 alerts"

# ========================================================================
# g) Scenario 1 — InterfaceDown (eth1 down -> pending -> firing -> resolved)
# ========================================================================
section "7/10: Scenario 1 — InterfaceDown on eth1 (Pending -> Firing -> Resolved)"

python3 sim/set-state.py interface eth1 down

wait_for_prom_alert_state "InterfaceDown" "ifName" "eth1" "pending" 30
wait_for_prom_alert_state "InterfaceDown" "ifName" "eth1" "firing" 45
wait_for_am_alert "InterfaceDown" "ifName" "eth1" "active" "netops-critical" 45

# Double-check eth3 admin-down still does NOT alert
ETH3_ALERT_COUNT="$(curl -fsS "${PROM_URL}/api/v1/alerts" | jq '[.data.alerts[] | select(.labels.ifName == "eth3")] | length')"
[[ "${ETH3_ALERT_COUNT}" == "0" ]] || fail "Admin-down eth3 unexpectedly triggered an alert!"

python3 sim/set-state.py interface eth1 up
wait_for_prom_alert_state "InterfaceDown" "ifName" "eth1" "absent" 30
wait_for_am_alert "InterfaceDown" "ifName" "eth1" "absent" "" 45

pass "Scenario 1 passed: InterfaceDown on eth1 went pending -> firing (netops-critical) -> resolved; eth3 stayed silent"

# ========================================================================
# h) Scenario 2 — InterfaceHighUtilization + Alertmanager Silence
# ========================================================================
section "8/10: Scenario 2 — InterfaceHighUtilization on eth0 + Alertmanager Silence"

python3 sim/set-state.py traffic eth0 920

wait_for_prom_alert_state "InterfaceHighUtilization" "ifName" "eth0" "pending" 60
wait_for_prom_alert_state "InterfaceHighUtilization" "ifName" "eth0" "firing" 45
wait_for_am_alert "InterfaceHighUtilization" "ifName" "eth0" "active" "netops-warning" 45

# Print live utilization while firing
HOT_UTIL="$(curl -fsS -G "${PROM_URL}/api/v1/query" --data-urlencode 'query=(rate(ifHCInOctets[30s]) * 8) / (ifHighSpeed * 1000000) * 100' \
  | jq -r '.data.result[] | select(.metric.ifName == "eth0") | .value[1]')"
log "Observed eth0 utilization while firing: ${HOT_UTIL}%"

# Create Alertmanager silence via API v2
NOW_UTC="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
END_UTC="$(date -u -d '+15 minutes' +%Y-%m-%dT%H:%M:%SZ)"
SILENCE_PAYLOAD="$(jq -nc \
  --arg starts "${NOW_UTC}" \
  --arg ends "${END_UTC}" \
  '{
    matchers: [
      {name: "alertname", value: "InterfaceHighUtilization", isRegex: false},
      {name: "ifName", value: "eth0", isRegex: false},
      {name: "instance", value: "edge-rtr1", isRegex: false}
    ],
    startsAt: $starts,
    endsAt: $ends,
    createdBy: "netops-lab",
    comment: "Planned ISP-A capacity upgrade window"
  }')"

CREATED_SILENCE_ID="$(curl -fsS -X POST "${AM_URL}/api/v2/silences" \
  -H 'Content-Type: application/json' \
  -d "${SILENCE_PAYLOAD}" | jq -r '.silenceID')"
[[ -n "${CREATED_SILENCE_ID}" && "${CREATED_SILENCE_ID}" != "null" ]] || fail "Failed to create Alertmanager silence"
log "Created Alertmanager silence ID: ${CREATED_SILENCE_ID}"

wait_for_am_alert "InterfaceHighUtilization" "ifName" "eth0" "suppressed" "netops-warning" 30

SILENCED_BY="$(curl -fsS "${AM_URL}/api/v2/alerts" | jq -r \
  '.[] | select(.labels.alertname == "InterfaceHighUtilization" and .labels.ifName == "eth0") | .status.silencedBy[]')"
[[ "${SILENCED_BY}" == *"${CREATED_SILENCE_ID}"* ]] || fail "Alert silencedBy did not contain ${CREATED_SILENCE_ID}"

# Restore traffic and confirm resolution
python3 sim/set-state.py traffic eth0 180
wait_for_prom_alert_state "InterfaceHighUtilization" "ifName" "eth0" "absent" 60
wait_for_am_alert "InterfaceHighUtilization" "ifName" "eth0" "absent" "" 45

# Expire silence and confirm expired
curl -fsS -X DELETE "${AM_URL}/api/v2/silence/${CREATED_SILENCE_ID}" >/dev/null
SILENCE_STATE="$(curl -fsS "${AM_URL}/api/v2/silence/${CREATED_SILENCE_ID}" | jq -r '.status.state')"
[[ "${SILENCE_STATE}" == "expired" ]] || fail "Expected silence state 'expired', got '${SILENCE_STATE}'"
CREATED_SILENCE_ID=""

pass "Scenario 2 passed: InterfaceHighUtilization pending -> firing (netops-warning) -> silenced (suppressed) -> resolved, silence expired"

# ========================================================================
# i) Scenario 3 — BGPPeerDown + Critical Grouping
# ========================================================================
section "9/10: Scenario 3 — BGPPeerDown on 198.51.100.2 + Alertmanager Grouping"

python3 sim/set-state.py bgp 198.51.100.2 down
python3 sim/set-state.py interface eth1 down

wait_for_prom_alert_state "BGPPeerDown" "bgpPeerRemoteAddr" "198.51.100.2" "pending" 30
wait_for_prom_alert_state "BGPPeerDown" "bgpPeerRemoteAddr" "198.51.100.2" "firing" 45
wait_for_prom_alert_state "InterfaceDown" "ifName" "eth1" "firing" 45

wait_for_am_alert "BGPPeerDown" "bgpPeerRemoteAddr" "198.51.100.2" "active" "netops-critical" 45
wait_for_am_alert "InterfaceDown" "ifName" "eth1" "active" "netops-critical" 45

# Verify Alertmanager groups both critical alerts under {instance="edge-rtr1", severity="critical"}
GROUPS_JSON="$(curl -fsS "${AM_URL}/api/v2/alerts/groups")"
GROUP_COUNT="$(printf '%s\n' "${GROUPS_JSON}" | jq '[.[] | select(.receiver.name == "netops-critical" and .labels.instance == "edge-rtr1" and .labels.severity == "critical") | .alerts[]] | length')"
log "Alertmanager netops-critical group alert count for edge-rtr1: ${GROUP_COUNT}"
printf '%s\n' "${GROUPS_JSON}" | jq '[.[] | select(.receiver.name == "netops-critical") | {receiver: .receiver.name, group_labels: .labels, alerts: [.alerts[].labels.alertname]}]'
[[ "${GROUP_COUNT}" == "2" ]] || fail "Expected 2 grouped critical alerts in Alertmanager, got ${GROUP_COUNT}"

# Restore both BGP peer and eth1
python3 sim/set-state.py bgp 198.51.100.2 up
python3 sim/set-state.py interface eth1 up

wait_for_prom_alert_state "BGPPeerDown" "bgpPeerRemoteAddr" "198.51.100.2" "absent" 30
wait_for_prom_alert_state "InterfaceDown" "ifName" "eth1" "absent" 30
wait_for_am_alert "BGPPeerDown" "bgpPeerRemoteAddr" "198.51.100.2" "absent" "" 45
wait_for_am_alert "InterfaceDown" "ifName" "eth1" "absent" "" 45

pass "Scenario 3 passed: BGPPeerDown + InterfaceDown grouped under netops-critical (instance=edge-rtr1, severity=critical) and resolved cleanly"

# ========================================================================
# j) Leave stack cleanly in baseline state
# ========================================================================
section "10/10: Final baseline check"

python3 sim/set-state.py reset
python3 sim/set-state.py show

FINAL_PROM_ALERTS="$(curl -fsS "${PROM_URL}/api/v1/alerts" | jq '.data.alerts | length')"
FINAL_AM_ALERTS="$(curl -fsS "${AM_URL}/api/v2/alerts" | jq 'length')"
FINAL_AM_SILENCES="$(curl -fsS "${AM_URL}/api/v2/silences" | jq '[.[] | select(.status.state == "active")] | length')"

[[ "${FINAL_PROM_ALERTS}" == "0" ]] || fail "Expected 0 Prometheus alerts at end, got ${FINAL_PROM_ALERTS}"
[[ "${FINAL_AM_ALERTS}" == "0" ]] || fail "Expected 0 Alertmanager alerts at end, got ${FINAL_AM_ALERTS}"
[[ "${FINAL_AM_SILENCES}" == "0" ]] || fail "Expected 0 active Alertmanager silences at end, got ${FINAL_AM_SILENCES}"

pass "Stack is running cleanly in baseline state (0 alerts, 0 active silences)"

printf '\n========================================================================\n'
printf 'ALL E2E CHECKS PASSED (%d/10)\n' "${PASS_COUNT}"
printf '========================================================================\n'
