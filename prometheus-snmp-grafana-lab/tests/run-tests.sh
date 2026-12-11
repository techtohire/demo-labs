#!/usr/bin/env bash
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${PROJECT_DIR}"

CONTAINERS=(
  "lab-device"
  "lab-snmp-exporter"
  "lab-prometheus"
  "lab-grafana"
  "lab-toolbox"
)

DEVICE_IP="172.28.10.10"
SNMP_COMMUNITY="labread"
EXPORTER_URL="http://172.28.10.20:9116"
PROM_URL="http://172.28.10.30:9090"
GRAFANA_URL="http://172.28.10.40:3000"
GRAFANA_AUTH="admin:labgrafana"

PASS_COUNT=0
FAIL_COUNT=0

record_pass() {
  local label="$1"
  local detail="$2"
  PASS_COUNT=$((PASS_COUNT + 1))
  printf '[PASS] %s: %s\n' "${label}" "${detail}"
}

record_fail() {
  local label="$1"
  local detail="$2"
  FAIL_COUNT=$((FAIL_COUNT + 1))
  printf '[FAIL] %s: %s\n' "${label}" "${detail}"
}

toolbox_exec() {
  docker exec lab-toolbox "$@"
}

toolbox_jq() {
  docker exec -i lab-toolbox jq "$@"
}

wait_for_containers_running() {
  local timeout="${1:-35}"
  local elapsed=0
  local all_up=0
  while (( elapsed < timeout )); do
    all_up=1
    for c in "${CONTAINERS[@]}"; do
      local running
      running="$(docker inspect -f '{{.State.Running}}' "${c}" 2>/dev/null || echo "false")"
      if [[ "${running}" != "true" ]]; then
        all_up=0
        break
      fi
    done
    if (( all_up == 1 )); then
      return 0
    fi
    sleep 1
    elapsed=$((elapsed + 1))
  done
  return 1
}

# Check 1: All 5 containers running + promtool check config
run_check_1() {
  local label="Check 1 (Containers & Prometheus config)"
  local not_running=()
  for c in "${CONTAINERS[@]}"; do
    local state
    state="$(docker inspect -f '{{.State.Running}}' "${c}" 2>/dev/null || echo "missing")"
    if [[ "${state}" != "true" ]]; then
      not_running+=("${c}=${state}")
    fi
  done

  if (( ${#not_running[@]} > 0 )); then
    record_fail "${label}" "containers not running: ${not_running[*]}"
    return 1
  fi

  local promtool_out
  if ! promtool_out="$(docker exec lab-prometheus promtool check config /etc/prometheus/prometheus.yml 2>&1)"; then
    record_fail "${label}" "promtool check config failed: ${promtool_out}"
    return 1
  fi

  local promtool_summary
  promtool_summary="$(printf '%s\n' "${promtool_out}" | grep -E 'SUCCESS|FAILED' | tail -n 1 || true)"
  if [[ -z "${promtool_summary}" ]]; then
    promtool_summary="$(printf '%s\n' "${promtool_out}" | tail -n 1)"
  fi

  record_pass "${label}" "all 5 containers running (${CONTAINERS[*]}); promtool: ${promtool_summary}"
  return 0
}

extract_hc_sample() {
  local raw="$1"
  local idx="${2:-}"
  local val=""
  if [[ -n "${idx}" ]]; then
    val="$(printf '%s\n' "${raw}" | awk -v suffix=".${idx}" -F'Counter64: ' '
      NF>1 {
        lhs=$1
        sub(/[[:space:]]*=[[:space:]]*$/, "", lhs)
        if (length(lhs) >= length(suffix) && substr(lhs, length(lhs) - length(suffix) + 1) == suffix) {
          v=$2
          gsub(/\r/, "", v)
          print v
          exit
        }
      }')"
  fi
  if [[ -z "${val}" || "${val}" == "0" ]]; then
    val="$(printf '%s\n' "${raw}" | awk -F'Counter64: ' '
      NF>1 {
        v=$2
        gsub(/\r/, "", v)
        if (first == "") first = v
        if (v + 0 > 0) { print v; found = 1; exit }
      }
      END { if (!found) print first }')"
  fi
  printf '%s' "${val}"
}

# Check 2: Direct SNMP queries from lab-toolbox -> lab-device
run_check_2() {
  local label="${1:-Check 2 (Direct SNMP v2c IF-MIB query)}"
  local sys_name=""
  local elapsed=0

  # Allow brief startup time for snmpd right after container start/restart
  while (( elapsed < 25 )); do
    local raw_sys
    if raw_sys="$(toolbox_exec snmpget -v2c -c "${SNMP_COMMUNITY}" -Oqv "${DEVICE_IP}" 1.3.6.1.2.1.1.5.0 2>/dev/null)"; then
      sys_name="$(printf '%s' "${raw_sys}" | tr -d '"\r\n')"
      if [[ "${sys_name}" == "r1-core" ]]; then
        break
      fi
    fi
    sleep 1
    elapsed=$((elapsed + 1))
  done

  if [[ "${sys_name}" != "r1-core" ]]; then
    record_fail "${label}" "expected sysName=r1-core, got '${sys_name:-<unreachable>}'"
    return 1
  fi

  local if_raw
  if ! if_raw="$(toolbox_exec snmpwalk -v2c -c "${SNMP_COMMUNITY}" -On "${DEVICE_IP}" 1.3.6.1.2.1.2.2.1.2 2>&1)"; then
    record_fail "${label}" "snmpwalk ifDescr failed: ${if_raw}"
    return 1
  fi

  local if_list eth0_idx
  if_list="$(printf '%s\n' "${if_raw}" | awk -F' = STRING: ' 'NF>1 {v=$2; gsub(/["\r]/, "", v); if (v != "") print v}')"
  eth0_idx="$(printf '%s\n' "${if_raw}" | awk -F' = STRING: ' 'NF>1 {v=$2; gsub(/["\r]/, "", v); if (v == "eth0") {oid=$1; sub(/^.*\./, "", oid); print oid; exit}}')"
  local if_count
  if_count="$(printf '%s\n' "${if_list}" | sed '/^[[:space:]]*$/d' | wc -l | tr -d ' ')"

  if (( if_count < 2 )) || ! printf '%s\n' "${if_list}" | grep -Fxq "eth0" || ! printf '%s\n' "${if_list}" | grep -Fxq "dummy0"; then
    local joined_if
    joined_if="$(printf '%s\n' "${if_list}" | paste -sd ',' -)"
    record_fail "${label}" "expected >=2 interfaces including eth0 and dummy0, got (${if_count}): ${joined_if}"
    return 1
  fi

  local hc_in_raw hc_out_raw
  if ! hc_in_raw="$(toolbox_exec snmpwalk -v2c -c "${SNMP_COMMUNITY}" "${DEVICE_IP}" 1.3.6.1.2.1.31.1.1.1.6 2>&1)"; then
    record_fail "${label}" "snmpwalk ifHCInOctets failed: ${hc_in_raw}"
    return 1
  fi
  if ! hc_out_raw="$(toolbox_exec snmpwalk -v2c -c "${SNMP_COMMUNITY}" "${DEVICE_IP}" 1.3.6.1.2.1.31.1.1.1.10 2>&1)"; then
    record_fail "${label}" "snmpwalk ifHCOutOctets failed: ${hc_out_raw}"
    return 1
  fi

  local hc_in_count hc_out_count
  hc_in_count="$(printf '%s\n' "${hc_in_raw}" | grep -Ec 'Counter64:[[:space:]]*[0-9]+' || true)"
  hc_out_count="$(printf '%s\n' "${hc_out_raw}" | grep -Ec 'Counter64:[[:space:]]*[0-9]+' || true)"

  if (( hc_in_count < 1 || hc_out_count < 1 )); then
    record_fail "${label}" "missing 64-bit Counter64 values (ifHCInOctets=${hc_in_count}, ifHCOutOctets=${hc_out_count})"
    return 1
  fi

  local joined_ifs sample_in sample_out
  joined_ifs="$(printf '%s\n' "${if_list}" | paste -sd ',' -)"
  sample_in="$(extract_hc_sample "${hc_in_raw}" "${eth0_idx}")"
  sample_out="$(extract_hc_sample "${hc_out_raw}" "${eth0_idx}")"

  record_pass "${label}" "sysName=${sys_name}; interfaces(${if_count})=[${joined_ifs}]; ifHCInOctets(${hc_in_count} rows, eth0 sample=${sample_in}); ifHCOutOctets(${hc_out_count} rows, eth0 sample=${sample_out})"
  return 0
}

# Check 3: SNMP Exporter scrape endpoint
run_check_3() {
  local label="${1:-Check 3 (SNMP Exporter scrape endpoint)}"
  local scrape_url="${EXPORTER_URL}/snmp?target=${DEVICE_IP}&module=if_mib&auth=labread_v2"
  local body=""
  local elapsed=0
  local ok=0

  while (( elapsed < 25 )); do
    if body="$(toolbox_exec curl -fsS "${scrape_url}" 2>/dev/null)"; then
      ok=1
      break
    fi
    sleep 1
    elapsed=$((elapsed + 1))
  done

  if (( ok == 0 )); then
    record_fail "${label}" "curl failed against ${scrape_url}"
    return 1
  fi

  local in_line out_line
  in_line="$(printf '%s\n' "${body}" | grep -E '^ifHCInOctets\{[^}]*ifDescr="eth0"[^}]*\}[[:space:]]+[0-9]' | head -n 1 || true)"
  out_line="$(printf '%s\n' "${body}" | grep -E '^ifHCOutOctets\{[^}]*ifDescr="eth0"[^}]*\}[[:space:]]+[0-9]' | head -n 1 || true)"

  if [[ -z "${in_line}" || -z "${out_line}" ]]; then
    record_fail "${label}" "HTTP 200 returned, but missing eth0 ifHCInOctets/ifHCOutOctets metric lines"
    return 1
  fi

  record_pass "${label}" "HTTP 200; ${in_line} | ${out_line}"
  return 0
}

# Check 4: Prometheus target health, raw counters, live traffic generation, and positive rate()
run_check_4() {
  local label="${1:-Check 4 (Prometheus scrape, live traffic & rate())}"
  local elapsed=0
  local target_health=""

  while (( elapsed < 35 )); do
    local targets_json
    if targets_json="$(toolbox_exec curl -fsS "${PROM_URL}/api/v1/targets" 2>/dev/null)"; then
      target_health="$(toolbox_jq -r --arg inst "${DEVICE_IP}" \
        '[.data.activeTargets[] | select(.labels.instance == $inst) | .health] | first // ""' \
        <<< "${targets_json}" 2>/dev/null || true)"
      if [[ "${target_health}" == "up" ]]; then
        break
      fi
    fi
    sleep 1
    elapsed=$((elapsed + 1))
  done

  if [[ "${target_health}" != "up" ]]; then
    record_fail "${label}" "target ${DEVICE_IP} did not reach health=up within 35s (last health='${target_health:-<none>}')"
    return 1
  fi

  # Verify raw 64-bit counters return non-empty samples (brief retry if first scrape just finished)
  local in_raw_json="" out_raw_json="" in_len=0 out_len=0
  elapsed=0
  while (( elapsed < 15 )); do
    in_raw_json="$(toolbox_exec curl -fsSG --data-urlencode "query=ifHCInOctets{instance=\"${DEVICE_IP}\"}" "${PROM_URL}/api/v1/query" 2>/dev/null || true)"
    out_raw_json="$(toolbox_exec curl -fsSG --data-urlencode "query=ifHCOutOctets{instance=\"${DEVICE_IP}\"}" "${PROM_URL}/api/v1/query" 2>/dev/null || true)"
    in_len="$(toolbox_jq -r 'if .status == "success" then (.data.result | length) else 0 end' <<< "${in_raw_json}" 2>/dev/null || echo 0)"
    out_len="$(toolbox_jq -r 'if .status == "success" then (.data.result | length) else 0 end' <<< "${out_raw_json}" 2>/dev/null || echo 0)"
    if (( in_len > 0 && out_len > 0 )); then
      break
    fi
    sleep 1
    elapsed=$((elapsed + 1))
  done

  if (( in_len < 1 || out_len < 1 )); then
    record_fail "${label}" "raw counters empty (ifHCInOctets=${in_len}, ifHCOutOctets=${out_len})"
    return 1
  fi

  local eth0_in_raw eth0_out_raw
  eth0_in_raw="$(toolbox_jq -r '[.data.result[] | select(.metric.ifDescr == "eth0") | .value[1]] | first // "n/a"' <<< "${in_raw_json}" 2>/dev/null || echo "n/a")"
  eth0_out_raw="$(toolbox_jq -r '[.data.result[] | select(.metric.ifDescr == "eth0") | .value[1]] | first // "n/a"' <<< "${out_raw_json}" 2>/dev/null || echo "n/a")"

  # Generate live traffic across at least two 5s scrape intervals
  local ping_out
  if ! ping_out="$(toolbox_exec ping -c 35 -i 0.25 -s 1024 "${DEVICE_IP}" 2>&1)"; then
    record_fail "${label}" "live traffic ping failed: $(printf '%s\n' "${ping_out}" | tail -n 2)"
    return 1
  fi
  sleep 6

  local rate_in_json rate_out_json
  if ! rate_in_json="$(toolbox_exec curl -fsSG --data-urlencode "query=rate(ifHCInOctets{instance=\"${DEVICE_IP}\"}[1m])" "${PROM_URL}/api/v1/query" 2>&1)"; then
    record_fail "${label}" "Prometheus rate(ifHCInOctets) query failed: ${rate_in_json}"
    return 1
  fi
  if ! rate_out_json="$(toolbox_exec curl -fsSG --data-urlencode "query=rate(ifHCOutOctets{instance=\"${DEVICE_IP}\"}[1m])" "${PROM_URL}/api/v1/query" 2>&1)"; then
    record_fail "${label}" "Prometheus rate(ifHCOutOctets) query failed: ${rate_out_json}"
    return 1
  fi

  local rate_in_ok rate_out_ok rate_in_val rate_out_val
  rate_in_ok="$(toolbox_jq -r 'if .status == "success" and any(.data.result[]; .metric.ifDescr == "eth0" and (.value[1] | tonumber) > 0) then "yes" else "no" end' <<< "${rate_in_json}" 2>/dev/null || echo "no")"
  rate_out_ok="$(toolbox_jq -r 'if .status == "success" and any(.data.result[]; .metric.ifDescr == "eth0" and (.value[1] | tonumber) > 0) then "yes" else "no" end' <<< "${rate_out_json}" 2>/dev/null || echo "no")"
  rate_in_val="$(toolbox_jq -r '[.data.result[] | select(.metric.ifDescr == "eth0") | .value[1]] | first // "none"' <<< "${rate_in_json}" 2>/dev/null || echo "none")"
  rate_out_val="$(toolbox_jq -r '[.data.result[] | select(.metric.ifDescr == "eth0") | .value[1]] | first // "none"' <<< "${rate_out_json}" 2>/dev/null || echo "none")"

  if [[ "${rate_in_ok}" != "yes" || "${rate_out_ok}" != "yes" ]]; then
    record_fail "${label}" "expected positive eth0 rate (>0), got in=${rate_in_val} B/s, out=${rate_out_val} B/s"
    return 1
  fi

  local ping_summary
  ping_summary="$(printf '%s\n' "${ping_out}" | grep 'packets transmitted' | head -n 1 || true)"

  record_pass "${label}" "target=up; eth0 counters in=${eth0_in_raw} out=${eth0_out_raw}; traffic=(${ping_summary}); eth0 rate in=${rate_in_val} B/s, out=${rate_out_val} B/s"
  return 0
}

# Check 5: Grafana health, provisioned datasource, provisioned dashboard, and live proxy query
run_check_5() {
  local label="Check 5 (Grafana provisioning & live proxy query)"
  local elapsed=0
  local db_status=""

  while (( elapsed < 180 )); do
    local health_json
    if health_json="$(toolbox_exec curl -fsS -u "${GRAFANA_AUTH}" "${GRAFANA_URL}/api/health" 2>/dev/null)"; then
      db_status="$(toolbox_jq -r '.database // ""' <<< "${health_json}" 2>/dev/null || true)"
      if [[ "${db_status}" == "ok" ]]; then
        break
      fi
    fi
    sleep 1
    elapsed=$((elapsed + 1))
  done

  if [[ "${db_status}" != "ok" ]]; then
    record_fail "${label}" "Grafana /api/health database != ok within 180s (got '${db_status:-<unreachable>}')"
    return 1
  fi

  # Verify provisioned Prometheus datasource
  local ds_json ds_type ds_name
  if ! ds_json="$(toolbox_exec curl -fsS -u "${GRAFANA_AUTH}" "${GRAFANA_URL}/api/datasources/uid/prometheus-lab" 2>&1)"; then
    record_fail "${label}" "datasource uid prometheus-lab not found: ${ds_json}"
    return 1
  fi
  ds_type="$(toolbox_jq -r '.type // ""' <<< "${ds_json}" 2>/dev/null || true)"
  ds_name="$(toolbox_jq -r '.name // ""' <<< "${ds_json}" 2>/dev/null || true)"
  if [[ "${ds_type}" != "prometheus" ]]; then
    record_fail "${label}" "expected datasource type=prometheus, got '${ds_type}'"
    return 1
  fi

  # Verify dashboard search finds netops-if-traffic
  local search_json dash_uid dash_title
  if ! search_json="$(toolbox_exec curl -fsS -u "${GRAFANA_AUTH}" "${GRAFANA_URL}/api/search?query=Interface" 2>&1)"; then
    record_fail "${label}" "Grafana /api/search failed: ${search_json}"
    return 1
  fi
  dash_uid="$(toolbox_jq -r '[.[] | select(.uid == "netops-if-traffic") | .uid] | first // ""' <<< "${search_json}" 2>/dev/null || true)"
  dash_title="$(toolbox_jq -r '[.[] | select(.uid == "netops-if-traffic") | .title] | first // ""' <<< "${search_json}" 2>/dev/null || true)"
  if [[ "${dash_uid}" != "netops-if-traffic" ]]; then
    record_fail "${label}" "dashboard uid netops-if-traffic not found via /api/search?query=Interface"
    return 1
  fi

  # Fetch dashboard JSON and verify PromQL expressions
  local dash_json exprs_ok
  if ! dash_json="$(toolbox_exec curl -fsS -u "${GRAFANA_AUTH}" "${GRAFANA_URL}/api/dashboards/uid/netops-if-traffic" 2>&1)"; then
    record_fail "${label}" "failed to fetch /api/dashboards/uid/netops-if-traffic: ${dash_json}"
    return 1
  fi
  exprs_ok="$(toolbox_jq -r \
    '([.dashboard.panels[]?.targets[]?.expr // empty]) as $exprs
     | if ($exprs | any(contains("rate(ifHCInOctets{instance=\"172.28.10.10\"}[1m])")))
          and ($exprs | any(contains("rate(ifHCOutOctets{instance=\"172.28.10.10\"}[1m])")))
       then "yes" else "no" end' \
    <<< "${dash_json}" 2>/dev/null || echo "no")"
  if [[ "${exprs_ok}" != "yes" ]]; then
    record_fail "${label}" "dashboard panels missing expected rate(ifHCInOctets/ifHCOutOctets) PromQL expressions"
    return 1
  fi

  # Live query through Grafana's datasource proxy
  local proxy_json proxy_ok proxy_eth0_bps
  if ! proxy_json="$(toolbox_exec curl -fsSG -u "${GRAFANA_AUTH}" \
    --data-urlencode "query=rate(ifHCInOctets{instance=\"${DEVICE_IP}\"}[1m]) * 8" \
    "${GRAFANA_URL}/api/datasources/proxy/uid/prometheus-lab/api/v1/query" 2>&1)"; then
    record_fail "${label}" "Grafana proxy query failed: ${proxy_json}"
    return 1
  fi

  proxy_ok="$(toolbox_jq -r 'if .status == "success" and (.data.result | length) > 0 and any(.data.result[]; .metric.ifDescr == "eth0" and (.value[1] | tonumber) > 0) then "yes" else "no" end' <<< "${proxy_json}" 2>/dev/null || echo "no")"
  proxy_eth0_bps="$(toolbox_jq -r '[.data.result[] | select(.metric.ifDescr == "eth0") | .value[1]] | first // "none"' <<< "${proxy_json}" 2>/dev/null || echo "none")"

  if [[ "${proxy_ok}" != "yes" ]]; then
    record_fail "${label}" "Grafana proxy query did not return positive eth0 bps (got '${proxy_eth0_bps}')"
    return 1
  fi

  record_pass "${label}" "health=ok; datasource=${ds_name}(${ds_type}, uid=prometheus-lab); dashboard=${dash_uid} ('${dash_title}'); PromQL verified; proxy eth0=${proxy_eth0_bps} bps"
  return 0
}

# Check 6: Reproducibility check (docker compose down -> up -d -> re-verify checks 2, 3, 4)
run_check_6() {
  local label="Check 6 (Reproducibility after down/up restart)"

  printf '[INFO] %s: running docker compose down && docker compose up -d ...\n' "${label}"
  if ! docker compose down >/dev/null 2>&1; then
    record_fail "${label}" "docker compose down failed"
    return 1
  fi
  if ! docker compose up -d >/dev/null 2>&1; then
    record_fail "${label}" "docker compose up -d failed"
    return 1
  fi

  if ! wait_for_containers_running 35; then
    record_fail "${label}" "containers did not all return to running state within 35s"
    return 1
  fi

  local sub_failures=0
  run_check_2 "Check 6a (Post-restart Check 2: Direct SNMP)" || sub_failures=$((sub_failures + 1))
  run_check_3 "Check 6b (Post-restart Check 3: SNMP Exporter)" || sub_failures=$((sub_failures + 1))
  run_check_4 "Check 6c (Post-restart Check 4: Prometheus & rate())" || sub_failures=$((sub_failures + 1))

  if (( sub_failures > 0 )); then
    record_fail "${label}" "${sub_failures} post-restart sub-check(s) failed"
    return 1
  fi

  record_pass "${label}" "clean down/up succeeded and post-restart Checks 2, 3, and 4 all passed"
  return 0
}

echo "=== Prometheus + SNMP Exporter + Grafana Lab Proof Suite ==="
run_check_1
run_check_2
run_check_3
run_check_4
run_check_5
run_check_6

echo "=== Summary: ${PASS_COUNT} passed, ${FAIL_COUNT} failed ==="
if (( FAIL_COUNT > 0 )); then
  exit 1
fi
exit 0
