#!/usr/bin/env bash
# test_02_mirror_zeek.sh
# Verifies:
#   1. Real Open vSwitch mirror configured on ovs-br1 (`ovs-vsctl list mirror`)
#   2. sensor eth2 is UP, promiscuous, with no IPv4 address
#   3. Zeek is actively capturing on sensor eth2
#   4. Active Zeek conn.log, http.log, dns.log contain:
#      - simulated beacon:       10.20.0.10 -> 198.51.100.10 (cdn-sync.telemetry-lab.example)
#      - benign periodic control: 10.20.0.20 -> 198.51.100.30 (updates.corp-lab.example)
#      - normal intranet traffic: 10.20.0.10/20 -> 198.51.100.20 (portal.corp-lab.example)
#   5. sensor ~/rita-lab/.env exists with mode 600 (NEVER prints its contents)

set -uo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib_common.sh
source "$SCRIPT_DIR/lib_common.sh"

section "Test 02: OVS SPAN Mirror & Zeek Live Capture Verification"

# 1. Verify OVS mirror on ovs-br1 via GNS3 API container_id + docker exec
info "Inspecting real Open vSwitch mirror on ovs-br1..."
OVS_CID="$(python3 - "$GNS3_PROJECT_NAME" <<'PYEOF'
import base64, configparser, json, sys, urllib.request
from pathlib import Path

project_name = sys.argv[1]
conf = configparser.ConfigParser()
conf.read(Path.home() / ".config" / "GNS3" / "2.2" / "gns3_server.conf")
host = conf.get("Server", "host", fallback="127.0.0.1")
if host == "localhost":
    host = "127.0.0.1"
port = conf.get("Server", "port", fallback="3080")
user = conf.get("Server", "user", fallback="admin")
pw = conf.get("Server", "password", fallback="")
base = f"http://{host}:{port}/v2"
auth = "Basic " + base64.b64encode(f"{user}:{pw}".encode()).decode()

def api_get(path):
    req = urllib.request.Request(f"{base}{path}", headers={"Authorization": auth})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read().decode())

proj = next(p for p in api_get("/projects") if p["name"] == project_name)
nodes = api_get(f"/projects/{proj['project_id']}/nodes")
ovs = next(n for n in nodes if n["name"] == "ovs-br1")
print(ovs.get("properties", {}).get("container_id", ""))
PYEOF
)"

if [[ -z "$OVS_CID" ]]; then
  fail "Could not locate ovs-br1 Docker container_id via GNS3 API"
else
  MIRROR_OUT="$(docker exec "$OVS_CID" ovs-vsctl list mirror 2>&1)"
  BRIDGE_OUT="$(docker exec "$OVS_CID" ovs-vsctl show 2>&1)"
  printf -- "--- ovs-br1: ovs-vsctl list mirror ---\n%s\n" "$MIRROR_OUT"
  printf -- "--- ovs-br1: ovs-vsctl show ---\n%s\n" "$BRIDGE_OUT"
  if [[ -n "$MIRROR_OUT" ]] \
     && printf "%s\n" "$MIRROR_OUT" | grep -q 'output_port' \
     && printf "%s\n" "$MIRROR_OUT" | grep -q 'select_src_port' \
     && printf "%s\n" "$MIRROR_OUT" | grep -q 'select_dst_port' \
     && ! printf "%s\n" "$MIRROR_OUT" | grep -q 'output_port[[:space:]]*:[[:space:]]*\[\]'; then
    pass "Real OVS mirror is active on ovs-br1 (select_src_port, select_dst_port, output_port populated)"
  else
    fail "OVS mirror on ovs-br1 is missing or incomplete"
  fi
fi

# 2. Verify sensor eth2 state & Zeek process
info "Checking sensor eth2 interface state and running Zeek process..."
SENSOR_PROC_OUT="$(ssh_sensor '
echo "--- ip -br link show eth2 ---"
ip -br link show eth2
echo "--- ip addr show eth2 ---"
ip addr show eth2
echo "--- Zeek process / service ---"
systemctl is-active zeek-mirror.service 2>/dev/null || true
pgrep -af "zeek.*eth2" || pgrep -af "/opt/zeek/bin/zeek" || true
' 2>&1)"
printf "%s\n" "$SENSOR_PROC_OUT"

if printf "%s\n" "$SENSOR_PROC_OUT" | grep -q 'PROMISC' \
   && ! printf "%s\n" "$SENSOR_PROC_OUT" | grep -Eq 'inet [0-9]+\.[0-9]+\.[0-9]+\.[0-9]+'; then
  pass "sensor eth2 is UP in PROMISC mode with no IPv4 address"
else
  fail "sensor eth2 is not in expected PROMISC / no-IPv4 SPAN state"
fi

if printf "%s\n" "$SENSOR_PROC_OUT" | grep -Eq 'zeek.*eth2|/opt/zeek/bin/zeek|^active$'; then
  pass "Zeek is running on sensor eth2"
else
  fail "Zeek process not detected on sensor eth2"
fi

# 3. Verify active Zeek logs contain beacon, benign periodic, and normal traffic
ZEEK_LOG_DIR="${ZEEK_LOG_DIR:-/var/log/zeek-lab/live}"
info "Checking Zeek conn.log, http.log, dns.log in $ZEEK_LOG_DIR..."
ZEEK_LOG_OUT="$(ssh_sensor "ZEEK_LOG_DIR='$ZEEK_LOG_DIR' python3 - <<'PYEOF'
import glob, os, sys

log_dir = os.environ['ZEEK_LOG_DIR']
# Support both live directory and rotated archive files if live was recently rotated
search_dirs = [log_dir, os.path.dirname(log_dir)]

def read_logs(prefix):
    paths = []
    for d in search_dirs:
        if os.path.isdir(d):
            paths.extend(sorted(glob.glob(os.path.join(d, f'{prefix}.log'))))
            paths.extend(sorted(glob.glob(os.path.join(d, '**', f'{prefix}*.log'), recursive=True)))
    # deduplicate preserving order
    seen = set()
    uniq = []
    for p in paths:
        if p not in seen and os.path.isfile(p):
            seen.add(p)
            uniq.append(p)
    lines = []
    for p in uniq:
        with open(p, 'r', encoding='utf-8', errors='ignore') as f:
            for ln in f:
                if not ln.startswith('#'):
                    lines.append(ln.rstrip('\n'))
    return uniq, lines

conn_files, conn_lines = read_logs('conn')
http_files, http_lines = read_logs('http')
dns_files, dns_lines = read_logs('dns')

print(f'conn.log files: {conn_files} ({len(conn_lines)} records)')
print(f'http.log files: {http_files} ({len(http_lines)} records)')
print(f'dns.log  files: {dns_files} ({len(dns_lines)} records)')

def count_match(lines, *needles):
    return sum(1 for ln in lines if all(n in ln for n in needles))

checks = {
    'conn_beacon_wkstn1_to_10': count_match(conn_lines, '10.20.0.10', '198.51.100.10'),
    'conn_benign_wkstn2_to_30': count_match(conn_lines, '10.20.0.20', '198.51.100.30'),
    'conn_normal_to_20':        count_match(conn_lines, '198.51.100.20'),
    'http_beacon_checkin':      count_match(http_lines, '10.20.0.10', '198.51.100.10', 'cdn-sync.telemetry-lab.example'),
    'http_benign_updates':      count_match(http_lines, '10.20.0.20', '198.51.100.30', 'updates.corp-lab.example'),
    'http_normal_portal':       count_match(http_lines, '198.51.100.20', 'portal.corp-lab.example'),
    'dns_cdn_sync':             count_match(dns_lines, 'cdn-sync.telemetry-lab.example'),
    'dns_updates':              count_match(dns_lines, 'updates.corp-lab.example'),
    'dns_portal':               count_match(dns_lines, 'portal.corp-lab.example'),
}

for k, v in checks.items():
    print(f'  {k:28s} = {v}')

missing = [k for k, v in checks.items() if v == 0]
if missing:
    print(f'MISSING: {missing}', file=sys.stderr)
    sys.exit(1)
PYEOF
" 2>&1)"
ZEEK_LOG_RC=$?
printf "%s\n" "$ZEEK_LOG_OUT"
if [[ $ZEEK_LOG_RC -eq 0 ]]; then
  pass "Zeek conn.log, http.log, and dns.log contain beacon, benign periodic, and normal traffic"
else
  fail "Zeek logs are missing one or more expected traffic flows"
fi

# 4. Verify .env permissions on sensor (mode 600, never print content)
ENV_PERM="$(ssh_sensor "stat -c '%a' ~/rita-lab/.env 2>/dev/null || echo missing")"
if [[ "$ENV_PERM" == "600" ]]; then
  pass "sensor ~/rita-lab/.env exists with strict permissions (600)"
else
  fail "sensor ~/rita-lab/.env permissions expected 600, got: $ENV_PERM"
fi

print_summary "test_02_mirror_zeek"
