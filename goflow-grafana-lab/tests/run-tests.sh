#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
cd "${REPO_ROOT}"

# Lab constants (shared contract)
GRAFANA_USER="admin"
GRAFANA_PASS="goflow-lab-admin-2026"
GRAFANA_BASE="http://grafana:3000"
DS_UID="goflow-prometheus"
DASH_UID="goflow-lab-flows"
SRC_IP="10.200.1.10"
DST_IP="10.200.2.10"
PRIMARY_PORT="8081"
FRESHNESS_PORT="9091"
FLOWS_FILE="/var/lib/goflow/flows.jsonl"

SKIP_REPRO=0
CHECKS_1_TO_4=0

usage() {
  cat <<EOF
Usage: $0 [--skip-repro] [--checks-1-to-4]

Options:
  --skip-repro     Run Checks 0 through 5 (skip Check 6 teardown & reproducibility)
  --checks-1-to-4  Run Check 0 and Checks 1 through 4 only (used by Check 6)
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --skip-repro)
      SKIP_REPRO=1
      shift
      ;;
    --checks-1-to-4)
      CHECKS_1_TO_4=1
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      usage >&2
      exit 2
      ;;
  esac
done

section() {
  echo ""
  echo "========================================================================"
  echo "  $1"
  echo "========================================================================"
}

info() {
  echo "[INFO] $*"
}

pass() {
  echo "[PASS] $*"
}

fail() {
  echo "[FAIL] $*" >&2
  exit 1
}

wait_for_service_running() {
  local svc="$1"
  local timeout="${2:-30}"
  local elapsed=0
  while (( elapsed < timeout )); do
    if docker compose ps --status running --services 2>/dev/null | grep -qx "${svc}"; then
      return 0
    fi
    sleep 1
    elapsed=$((elapsed + 1))
  done
  return 1
}

wait_for_ospf_route() {
  local timeout="${1:-45}"
  local elapsed=0
  info "Waiting for OSPF route convergence (client1 -> ${DST_IP}, timeout ${timeout}s)..."
  while (( elapsed < timeout )); do
    if docker compose exec -T client1 ping -c 1 -W 2 "${DST_IP}" >/dev/null 2>&1; then
      info "OSPF end-to-end reachability confirmed (${elapsed}s)."
      return 0
    fi
    sleep 2
    elapsed=$((elapsed + 2))
  done
  echo "--- Diagnostics: r1 OSPF neighbors & routes ---" >&2
  docker compose exec -T r1 vtysh -c "show ip ospf neighbor" -c "show ip route" 2>&1 || true
  return 1
}

wait_for_grafana_ready() {
  local timeout="${1:-90}"
  local elapsed=0
  info "Waiting for Grafana API health (timeout ${timeout}s)..."
  while (( elapsed < timeout )); do
    local health
    if health="$(docker compose exec -T toolbox curl -fsS "${GRAFANA_BASE}/api/health" 2>/dev/null)"; then
      if printf '%s' "${health}" | grep -qi '"database"[[:space:]]*:[[:space:]]*"ok"'; then
        info "Grafana API healthy (${elapsed}s): ${health}"
        return 0
      fi
    fi
    sleep 2
    elapsed=$((elapsed + 2))
  done
  return 1
}

# Query /var/lib/goflow/flows.jsonl inside toolbox.
# Outputs: "<total_bytes> <total_packets> <record_count>"
query_flows_file_stats() {
  local src_ip="$1"
  local dst_ip="$2"
  local dst_port="$3"
  docker compose exec -T toolbox python3 - "${FLOWS_FILE}" "${src_ip}" "${dst_ip}" "${dst_port}" <<'PY'
import json
import os
import sys

path, src_ip, dst_ip, dst_port = sys.argv[1:5]
total_bytes = 0
total_packets = 0
count = 0

if os.path.exists(path):
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                rec = json.loads(line)
            except json.JSONDecodeError:
                continue
            s = str(rec.get("src_addr", rec.get("SrcAddr", "")))
            d = str(rec.get("dst_addr", rec.get("DstAddr", "")))
            p = rec.get("dst_port", rec.get("DstPort", ""))
            if s == src_ip and d == dst_ip and str(p) == str(dst_port):
                b = int(rec.get("bytes", rec.get("Bytes", 0)) or 0)
                k = int(rec.get("packets", rec.get("Packets", 0)) or 0)
                total_bytes += b
                total_packets += k
                count += 1

print(f"{total_bytes} {total_packets} {count}")
PY
}

# Print last N matching JSON flow records for (src_ip, dst_ip, dst_port)
# If dst_port == "ICMP", matches proto ICMP / 1.
print_matching_flows() {
  local src_ip="$1"
  local dst_ip="$2"
  local filter="$3"
  local limit="${4:-5}"
  docker compose exec -T toolbox python3 - "${FLOWS_FILE}" "${src_ip}" "${dst_ip}" "${filter}" "${limit}" <<'PY'
import json
import os
import sys

path, src_ip, dst_ip, filt, limit_s = sys.argv[1:6]
limit = int(limit_s)
matches = []

if os.path.exists(path):
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        for line in fh:
            raw = line.strip()
            if not raw:
                continue
            try:
                rec = json.loads(raw)
            except json.JSONDecodeError:
                continue
            s = str(rec.get("src_addr", rec.get("SrcAddr", "")))
            d = str(rec.get("dst_addr", rec.get("DstAddr", "")))
            if s != src_ip or d != dst_ip:
                continue
            if filt == "ICMP":
                proto = str(rec.get("proto", rec.get("Proto", ""))).upper()
                if proto in ("ICMP", "1"):
                    matches.append(raw)
            else:
                p = str(rec.get("dst_port", rec.get("DstPort", "")))
                if p == str(filt):
                    matches.append(raw)

for item in matches[-limit:]:
    print(item)
PY
}

# Query Grafana /api/ds/query via toolbox.
# Mode "total": prints integer byte sum matching src_addr, dst_addr, dst_port (or 0 if none).
# Mode "excerpt": prints formatted JSON excerpt of the Grafana /api/ds/query response.
query_grafana_bytes() {
  local src_ip="$1"
  local dst_ip="$2"
  local dst_port="$3"
  local mode="${4:-total}"
  docker compose exec -T toolbox python3 - "${GRAFANA_BASE}" "${GRAFANA_USER}" "${GRAFANA_PASS}" "${DS_UID}" "${src_ip}" "${dst_ip}" "${dst_port}" "${mode}" <<'PY'
import base64
import json
import sys
import urllib.error
import urllib.request

base_url, user, password, ds_uid, src_ip, dst_ip, dst_port, mode = sys.argv[1:9]
expr = (
    f'sum by (src_addr, dst_addr, proto, dst_port) '
    f'(goflow_flow_bytes_total{{src_addr="{src_ip}",dst_addr="{dst_ip}",dst_port="{dst_port}"}})'
)
payload = {
    "queries": [
        {
            "refId": "A",
            "datasource": {"type": "prometheus", "uid": ds_uid},
            "expr": expr,
            "instant": True,
            "range": False,
        }
    ],
    "from": "now-15m",
    "to": "now",
}

token = base64.b64encode(f"{user}:{password}".encode("utf-8")).decode("ascii")
req = urllib.request.Request(
    f"{base_url}/api/ds/query",
    data=json.dumps(payload).encode("utf-8"),
    headers={
        "Content-Type": "application/json",
        "Authorization": f"Basic {token}",
    },
    method="POST",
)

try:
    with urllib.request.urlopen(req, timeout=10) as resp:
        body = json.loads(resp.read().decode("utf-8"))
except urllib.error.HTTPError as exc:
    err_body = exc.read().decode("utf-8", errors="replace")
    print(f"HTTP {exc.code}: {err_body}", file=sys.stderr)
    sys.exit(1)

res_a = body.get("results", {}).get("A", {})
frames = res_a.get("frames") or []

matched_total = 0.0
matched_frames = []

for frame in frames:
    fields = frame.get("schema", {}).get("fields", [])
    values = frame.get("data", {}).get("values", [])
    for idx, field in enumerate(fields):
        labels = field.get("labels") or {}
        if (
            labels.get("src_addr") == src_ip
            and labels.get("dst_addr") == dst_ip
            and str(labels.get("dst_port", "")) == str(dst_port)
        ):
            col = values[idx] if idx < len(values) else []
            non_null = [v for v in col if v is not None]
            if non_null:
                matched_total += float(non_null[-1])
                matched_frames.append(frame)

if mode == "excerpt":
    excerpt = {
        "query": expr,
        "status": res_a.get("status"),
        "matched_series_count": len(matched_frames),
        "matched_bytes_total": int(matched_total),
        "frames": matched_frames[:2],
    }
    print(json.dumps(excerpt, indent=2))
else:
    print(int(matched_total))
PY
}

# ==============================================================================
# Check 0: Zero published host ports
# ==============================================================================
check_0_zero_ports() {
  section "Check 0: Zero Published Host Ports"

  [[ -f "${REPO_ROOT}/docker-compose.yml" ]] || fail "Check 0: docker-compose.yml not found."

  if grep -nE '^[[:space:]]*ports[[:space:]]*:' "${REPO_ROOT}/docker-compose.yml" >/dev/null 2>&1; then
    grep -nE '^[[:space:]]*ports[[:space:]]*:' "${REPO_ROOT}/docker-compose.yml" >&2 || true
    fail "Check 0: Found forbidden 'ports:' declaration in docker-compose.yml."
  fi
  info "Confirmed docker-compose.yml contains zero 'ports:' declarations."

  local cids
  cids="$(docker compose ps -q)"
  [[ -n "${cids}" ]] || fail "Check 0: No Docker Compose containers found (is the stack up?)."

  # shellcheck disable=SC2086
  docker inspect ${cids} | python3 -c '
import json
import sys

containers = json.load(sys.stdin)
if not containers:
    print("No containers returned by docker inspect.", file=sys.stderr)
    sys.exit(1)

violations = []
checked = []
for c in containers:
    name = c.get("Name", "").lstrip("/")
    checked.append(name)
    pb = c.get("HostConfig", {}).get("PortBindings") or {}
    if pb:
        violations.append(f"{name}: HostConfig.PortBindings={pb}")
    ports = c.get("NetworkSettings", {}).get("Ports") or {}
    for container_port, bindings in ports.items():
        if bindings:
            violations.append(f"{name}: NetworkSettings.Ports[{container_port}]={bindings}")

names = ", ".join(sorted(checked))
print(f"[INFO] Inspected {len(checked)} project containers: {names}")
if violations:
    for v in violations:
        print(f"PORT VIOLATION: {v}", file=sys.stderr)
    sys.exit(1)
'
  pass "Check 0: Zero host port bindings verified across compose file and all running containers."
}

# ==============================================================================
# Check 1: Collector up (goflow2)
# ==============================================================================
check_1_collector_up() {
  section "Check 1: Collector Up (goflow2)"

  wait_for_service_running "goflow2" 20 || fail "Check 1: goflow2 container is not running."
  wait_for_service_running "toolbox" 20 || fail "Check 1: toolbox container is not running."
  info "goflow2 container is running."

  local logs
  logs="$(docker compose logs --no-color goflow2 2>&1)"

  if ! printf '%s\n' "${logs}" | grep -E 'scheme=netflow.*port=4739|netflow://.*4739' >/dev/null; then
    echo "${logs}" >&2
    fail "Check 1: goflow2 logs do not show NetFlow/IPFIX listener on port 4739."
  fi
  if ! printf '%s\n' "${logs}" | grep -E 'scheme=sflow.*port=6343|sflow://.*6343' >/dev/null; then
    echo "${logs}" >&2
    fail "Check 1: goflow2 logs do not show sFlow listener on port 6343."
  fi

  info "GoFlow2 listener log lines:"
  printf '%s\n' "${logs}" | grep -E 'starting GoFlow2|starting collection|4739|6343' | tail -n 10

  local metrics=""
  local elapsed=0
  while (( elapsed < 15 )); do
    if metrics="$(docker compose exec -T toolbox curl -fsS http://goflow2:8080/metrics 2>/dev/null)"; then
      break
    fi
    sleep 1
    elapsed=$((elapsed + 1))
  done
  [[ -n "${metrics}" ]] || fail "Check 1: Failed to fetch http://goflow2:8080/metrics via toolbox."

  if ! printf '%s\n' "${metrics}" | grep -E '^(goflow2_|promhttp_metric_handler_requests_total|go_info)' >/dev/null; then
    fail "Check 1: http://goflow2:8080/metrics did not return expected Prometheus exposition metrics."
  fi

  info "GoFlow2 /metrics excerpt:"
  printf '%s\n' "${metrics}" | grep -E '^(goflow2_|promhttp_metric_handler_requests_total|go_info)' | head -n 15

  pass "Check 1: goflow2 is running, listening on NetFlow/IPFIX 4739 & sFlow 6343, and serving :8080/metrics."
}

# ==============================================================================
# Check 2: Exporter configured (r1 / softflowd)
# ==============================================================================
check_2_exporter_configured() {
  section "Check 2: Exporter Configured (r1 softflowd)"

  wait_for_service_running "r1" 20 || fail "Check 2: r1 container is not running."

  local conf
  conf="$(docker compose exec -T r1 cat /etc/softflowd/softflowd.conf 2>/dev/null)" \
    || fail "Check 2: /etc/softflowd/softflowd.conf missing on r1."

  info "/etc/softflowd/softflowd.conf on r1:"
  printf '%s\n' "${conf}"

  if ! printf '%s\n' "${conf}" | grep -q '10\.200\.10\.10:4739'; then
    fail "Check 2: /etc/softflowd/softflowd.conf does not contain target 10.200.10.10:4739."
  fi
  if ! printf '%s\n' "${conf}" | grep -E '(^|[[:space:]])(-s[[:space:]]*1|SAMPLING(_RATE)?=["'\'']?1["'\'']?|sampling.*1)($|[[:space:]])' >/dev/null; then
    fail "Check 2: /etc/softflowd/softflowd.conf does not configure sampling rate 1."
  fi

  local proc_line
  proc_line="$(docker compose exec -T r1 pgrep -a softflowd 2>/dev/null)" \
    || fail "Check 2: softflowd process is not running on r1."
  info "Running softflowd process: ${proc_line}"

  local stats
  if ! stats="$(docker compose exec -T r1 softflowctl -c /var/run/softflowd.ctl statistics 2>/dev/null)"; then
    stats="$(docker compose exec -T r1 softflowctl statistics 2>/dev/null)" \
      || fail "Check 2: softflowctl statistics failed on r1."
  fi
  [[ -n "${stats}" ]] || fail "Check 2: softflowctl statistics returned empty output."
  info "softflowctl statistics:"
  printf '%s\n' "${stats}"

  pass "Check 2: r1 softflowd config verified (target 10.200.10.10:4739, sampling 1), process running, and softflowctl statistics succeeded."
}

# ==============================================================================
# Check 3: Flows arrive (Centerpiece Part 1)
# ==============================================================================
check_3_flows_arrive() {
  section "Check 3: Flows Arrive (Centerpiece Part 1)"

  wait_for_service_running "client1" 20 || fail "Check 3: client1 container is not running."
  wait_for_service_running "client2" 20 || fail "Check 3: client2 container is not running."
  wait_for_ospf_route 45 || fail "Check 3: OSPF route convergence failed (client1 cannot reach ${DST_IP})."

  local base_stats base_bytes base_pkts base_cnt
  base_stats="$(query_flows_file_stats "${SRC_IP}" "${DST_IP}" "${PRIMARY_PORT}")"
  read -r base_bytes base_pkts base_cnt <<< "${base_stats}"
  info "Pre-test flows.jsonl baseline (${SRC_IP} -> ${DST_IP}:${PRIMARY_PORT}): bytes=${base_bytes}, packets=${base_pkts}, records=${base_cnt}"

  info "Running primary traffic generator (./traffic/generate-traffic.sh primary)..."
  "${REPO_ROOT}/traffic/generate-traffic.sh" primary

  local timeout=35
  local elapsed=0
  local cur_bytes=0 cur_pkts=0 cur_cnt=0 delta_bytes=0 delta_pkts=0
  while (( elapsed <= timeout )); do
    local cur_stats
    cur_stats="$(query_flows_file_stats "${SRC_IP}" "${DST_IP}" "${PRIMARY_PORT}")"
    read -r cur_bytes cur_pkts cur_cnt <<< "${cur_stats}"
    delta_bytes=$((cur_bytes - base_bytes))
    delta_pkts=$((cur_pkts - base_pkts))
    if (( delta_bytes >= 100000 && delta_pkts > 0 )); then
      break
    fi
    sleep 2
    elapsed=$((elapsed + 2))
  done

  if (( delta_bytes < 100000 || delta_pkts <= 0 )); then
    echo "--- Diagnostics: tail of ${FLOWS_FILE} ---" >&2
    docker compose exec -T toolbox tail -n 20 "${FLOWS_FILE}" 2>&1 || true
    echo "--- Diagnostics: r1 softflowctl statistics ---" >&2
    docker compose exec -T r1 softflowctl -c /var/run/softflowd.ctl statistics 2>&1 || true
    fail "Check 3: Timed out waiting for flow records (delta_bytes=${delta_bytes}, expected >= 100000; delta_pkts=${delta_pkts}, expected > 0)."
  fi

  info "Observed flow arrival in ${FLOWS_FILE} after ${elapsed}s: delta_bytes=${delta_bytes}, delta_packets=${delta_pkts} (total bytes=${cur_bytes}, records=${cur_cnt})"
  info "Matching real JSON flow record(s) for ${SRC_IP} -> ${DST_IP}:${PRIMARY_PORT}:"
  print_matching_flows "${SRC_IP}" "${DST_IP}" "${PRIMARY_PORT}" 5

  local icmp_records
  icmp_records="$(print_matching_flows "${SRC_IP}" "${DST_IP}" "ICMP" 3)"
  if [[ -n "${icmp_records}" ]]; then
    info "Matching real ICMP JSON flow record(s) for ${SRC_IP} -> ${DST_IP}:"
    printf '%s\n' "${icmp_records}"
  else
    info "No ICMP flow record flushed yet (optional; TCP 8081 proof passed)."
  fi

  pass "Check 3: Real IPFIX flow records arrived in ${FLOWS_FILE} (+${delta_bytes} bytes, +${delta_pkts} packets on dst_port=${PRIMARY_PORT})."
}

# ==============================================================================
# Check 4: Dashboard renders data (Centerpiece Part 2)
# ==============================================================================
check_4_dashboard_renders_data() {
  section "Check 4: Dashboard Renders Data (Centerpiece Part 2)"

  wait_for_service_running "grafana" 20 || fail "Check 4: grafana container is not running."
  wait_for_service_running "prometheus" 20 || fail "Check 4: prometheus container is not running."
  wait_for_service_running "flow-metrics" 20 || fail "Check 4: flow-metrics container is not running."
  wait_for_grafana_ready 90 || fail "Check 4: Grafana API did not become healthy in time."

  # (a) Assert datasource exists and health reports OK
  local ds_meta
  ds_meta="$(docker compose exec -T toolbox curl -fsS -u "${GRAFANA_USER}:${GRAFANA_PASS}" \
    "${GRAFANA_BASE}/api/datasources/uid/${DS_UID}")" \
    || fail "Check 4a: Datasource UID '${DS_UID}' not found in Grafana."
  info "Datasource '${DS_UID}' metadata verified."

  local ds_health=""
  local elapsed=0
  local ds_ok=0
  while (( elapsed <= 15 )); do
    if ds_health="$(docker compose exec -T toolbox curl -fsS -u "${GRAFANA_USER}:${GRAFANA_PASS}" \
      "${GRAFANA_BASE}/api/datasources/uid/${DS_UID}/health" 2>/dev/null)"; then
      if printf '%s' "${ds_health}" | grep -qi '"status"[[:space:]]*:[[:space:]]*"ok"'; then
        ds_ok=1
        break
      fi
    fi
    sleep 2
    elapsed=$((elapsed + 2))
  done
  (( ds_ok == 1 )) || fail "Check 4a: Datasource '${DS_UID}' health check failed: ${ds_health}"
  info "Datasource '${DS_UID}' health: ${ds_health}"

  # (b) Assert dashboard exists and contains panels referencing goflow-prometheus and goflow_flow_bytes_total
  local dash_json
  dash_json="$(docker compose exec -T toolbox curl -fsS -u "${GRAFANA_USER}:${GRAFANA_PASS}" \
    "${GRAFANA_BASE}/api/dashboards/uid/${DASH_UID}")" \
    || fail "Check 4b: Dashboard UID '${DASH_UID}' not found in Grafana."

  printf '%s' "${dash_json}" | docker compose exec -T toolbox python3 -c '
import json
import sys

expected_uid, ds_uid = sys.argv[1:3]
data = json.load(sys.stdin)
dash = data.get("dashboard", {})
got_uid = dash.get("uid")
if got_uid != expected_uid:
    print(f"Unexpected dashboard uid: {got_uid}", file=sys.stderr)
    sys.exit(1)

raw = json.dumps(dash)
panels = dash.get("panels", [])
if not panels:
    print("Dashboard has no panels.", file=sys.stderr)
    sys.exit(1)
if ds_uid not in raw:
    print(f"Dashboard does not reference datasource UID {ds_uid}.", file=sys.stderr)
    sys.exit(1)
if "goflow_flow_bytes_total" not in raw:
    print("Dashboard does not reference metric goflow_flow_bytes_total.", file=sys.stderr)
    sys.exit(1)

title = dash.get("title")
uid = dash.get("uid")
print(f"[INFO] Dashboard verified: title={title!r}, uid={uid!r}, panels={len(panels)}")
' "${DASH_UID}" "${DS_UID}"

  # (c) Execute real panel query via Grafana /api/ds/query with bounded retry
  local timeout=25
  elapsed=0
  local grafana_bytes=0
  while (( elapsed <= timeout )); do
    grafana_bytes="$(query_grafana_bytes "${SRC_IP}" "${DST_IP}" "${PRIMARY_PORT}" "total" 2>/dev/null || echo 0)"
    if (( grafana_bytes >= 100000 )); then
      break
    fi
    sleep 2
    elapsed=$((elapsed + 2))
  done

  if (( grafana_bytes < 100000 )); then
    echo "--- Diagnostics: flow-metrics /metrics excerpt ---" >&2
    docker compose exec -T toolbox curl -fsS http://flow-metrics:9105/metrics 2>&1 | head -n 40 >&2 || true
    fail "Check 4c: Grafana /api/ds/query returned ${grafana_bytes} bytes for ${SRC_IP}->${DST_IP}:${PRIMARY_PORT} (expected >= 100000)."
  fi

  info "Grafana /api/ds/query returned ${grafana_bytes} bytes after ${elapsed}s. Response excerpt:"
  query_grafana_bytes "${SRC_IP}" "${DST_IP}" "${PRIMARY_PORT}" "excerpt"

  pass "Check 4: Grafana datasource OK, dashboard '${DASH_UID}' verified, and live /api/ds/query returned ${grafana_bytes} bytes for dst_port=${PRIMARY_PORT}."
}

# ==============================================================================
# Check 5: Fresh-flow freshness (dst_port=9091)
# ==============================================================================
check_5_freshness() {
  section "Check 5: Fresh-Flow Freshness (dst_port=${FRESHNESS_PORT})"

  local base_file_stats base_file_bytes base_file_pkts base_file_cnt
  base_file_stats="$(query_flows_file_stats "${SRC_IP}" "${DST_IP}" "${FRESHNESS_PORT}")"
  read -r base_file_bytes base_file_pkts base_file_cnt <<< "${base_file_stats}"

  local base_grafana_bytes
  base_grafana_bytes="$(query_grafana_bytes "${SRC_IP}" "${DST_IP}" "${FRESHNESS_PORT}" "total" 2>/dev/null || echo 0)"

  info "Pre-test baseline for dst_port=${FRESHNESS_PORT}: flows.jsonl bytes=${base_file_bytes} (pkts=${base_file_pkts}), Grafana bytes=${base_grafana_bytes}"

  info "Running freshness traffic generator (./traffic/generate-traffic.sh freshness)..."
  "${REPO_ROOT}/traffic/generate-traffic.sh" freshness

  # Poll flows.jsonl for >= 50000 byte increase
  local timeout_file=35
  local elapsed=0
  local cur_file_bytes=0 cur_file_pkts=0 cur_file_cnt=0 delta_file_bytes=0 delta_file_pkts=0
  while (( elapsed <= timeout_file )); do
    local cur_stats
    cur_stats="$(query_flows_file_stats "${SRC_IP}" "${DST_IP}" "${FRESHNESS_PORT}")"
    read -r cur_file_bytes cur_file_pkts cur_file_cnt <<< "${cur_stats}"
    delta_file_bytes=$((cur_file_bytes - base_file_bytes))
    delta_file_pkts=$((cur_file_pkts - base_file_pkts))
    if (( delta_file_bytes >= 50000 && delta_file_pkts > 0 )); then
      break
    fi
    sleep 2
    elapsed=$((elapsed + 2))
  done

  if (( delta_file_bytes < 50000 || delta_file_pkts <= 0 )); then
    fail "Check 5: Timed out waiting for fresh flows on dst_port=${FRESHNESS_PORT} in ${FLOWS_FILE} (delta_bytes=${delta_file_bytes}, expected >= 50000)."
  fi

  info "New flow record(s) landed in ${FLOWS_FILE} after ${elapsed}s (+${delta_file_bytes} bytes, +${delta_file_pkts} packets):"
  print_matching_flows "${SRC_IP}" "${DST_IP}" "${FRESHNESS_PORT}" 5

  # Poll Grafana /api/ds/query for strict increase >= 50000 bytes
  local timeout_grafana=25
  elapsed=0
  local cur_grafana_bytes=0 delta_grafana_bytes=0
  while (( elapsed <= timeout_grafana )); do
    cur_grafana_bytes="$(query_grafana_bytes "${SRC_IP}" "${DST_IP}" "${FRESHNESS_PORT}" "total" 2>/dev/null || echo 0)"
    delta_grafana_bytes=$((cur_grafana_bytes - base_grafana_bytes))
    if (( cur_grafana_bytes > base_grafana_bytes && delta_grafana_bytes >= 50000 )); then
      break
    fi
    sleep 2
    elapsed=$((elapsed + 2))
  done

  if (( cur_grafana_bytes <= base_grafana_bytes || delta_grafana_bytes < 50000 )); then
    fail "Check 5: Grafana /api/ds/query did not reflect fresh port ${FRESHNESS_PORT} bytes (before=${base_grafana_bytes}, after=${cur_grafana_bytes}, delta=${delta_grafana_bytes}, expected >= 50000)."
  fi

  info "Grafana /api/ds/query updated for dst_port=${FRESHNESS_PORT} after ${elapsed}s (before=${base_grafana_bytes}, after=${cur_grafana_bytes}, delta=+${delta_grafana_bytes}). Excerpt:"
  query_grafana_bytes "${SRC_IP}" "${DST_IP}" "${FRESHNESS_PORT}" "excerpt"

  pass "Check 5: Fresh port ${FRESHNESS_PORT} flow proved live end-to-end (+${delta_file_bytes} bytes in flows.jsonl, +${delta_grafana_bytes} bytes via Grafana API)."
}

# ==============================================================================
# Check 6: Clean teardown and reproducibility
# ==============================================================================
check_6_teardown_and_repro() {
  section "Check 6: Clean Teardown and Reproducibility"

  if command -v make >/dev/null 2>&1; then
    info "Running clean teardown and fresh rebuild (make clean && make up)..."
    make clean
    make up
  else
    info "Running clean teardown and fresh rebuild (docker compose down -v --remove-orphans && docker compose up -d --build; make not installed)..."
    docker compose down -v --remove-orphans
    docker compose up -d --build
  fi

  info "Waiting for core stack services after clean rebuild..."
  local svc
  for svc in goflow2 r1 r2 client1 client2 flow-metrics prometheus grafana toolbox; do
    wait_for_service_running "${svc}" 30 || fail "Check 6: Service '${svc}' failed to start after rebuild."
  done
  wait_for_grafana_ready 90 || fail "Check 6: Grafana failed to become healthy after rebuild."
  wait_for_ospf_route 45 || fail "Check 6: OSPF failed to converge after rebuild."

  info "Reproducing Checks 0 through 4 on freshly rebuilt stack..."
  "${BASH_SOURCE[0]}" --checks-1-to-4

  pass "Check 6: Clean teardown (make clean && make up) and full reproduction of Checks 0-4 succeeded."
}

main() {
  check_0_zero_ports
  check_1_collector_up
  check_2_exporter_configured
  check_3_flows_arrive
  check_4_dashboard_renders_data

  if (( CHECKS_1_TO_4 == 1 )); then
    echo ""
    echo "ALL CHECKS (0-4) PASSED."
    return 0
  fi

  check_5_freshness

  if (( SKIP_REPRO == 0 )); then
    check_6_teardown_and_repro
    echo ""
    echo "ALL CHECKS (0-6) PASSED."
  else
    echo ""
    echo "ALL CHECKS (0-5) PASSED (--skip-repro)."
  fi
}

main "$@"
