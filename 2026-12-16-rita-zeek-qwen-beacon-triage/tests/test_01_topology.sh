#!/usr/bin/env bash
# test_01_topology.sh
# Verifies:
#   1. GNS3 project `rita-zeek-qwen` exists and all 9 lab nodes are running via GNS3 v2 REST API
#   2. vyos-r1 OSPF neighbor FULL with frr-core + route to 198.51.100.0/24
#   3. frr-core OSPF FULL + eBGP Established with vyos-r2 (AS 65002)
#   4. vyos-r2 eBGP Established with frr-core (AS 65001) + advertising 198.51.100.0/24
#   5. DNS & HTTP reachability from wkstn1 and wkstn2 to all 3 RFC 5737 IPs on c2srv
#   6. Traffic & server systemd services active on wkstn1, wkstn2, c2srv

set -uo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib_common.sh
source "$SCRIPT_DIR/lib_common.sh"

section "Test 01: GNS3 Topology, Routing (OSPF/eBGP), DNS & HTTP Reachability"

# 1. Verify GNS3 project & all nodes running via GNS3 v2 REST API
info "Checking GNS3 project '$GNS3_PROJECT_NAME' and node states via GNS3 REST API..."
GNS3_CHECK_OUT="$(python3 - "$GNS3_PROJECT_NAME" <<'PYEOF'
import configparser
import json
import sys
import urllib.request
import base64
from pathlib import Path

project_name = sys.argv[1]
conf = configparser.ConfigParser()
conf_path = Path.home() / ".config" / "GNS3" / "2.2" / "gns3_server.conf"
if not conf_path.is_file():
    print(f"ERROR: Missing {conf_path}", file=sys.stderr)
    sys.exit(2)

conf.read(conf_path)
host = conf.get("Server", "host", fallback="127.0.0.1")
if host == "localhost":
    host = "127.0.0.1"
port = conf.get("Server", "port", fallback="3080")
user = conf.get("Server", "user", fallback="admin")
pw = conf.get("Server", "password", fallback="")
base = f"http://{host}:{port}/v2"
auth_hdr = "Basic " + base64.b64encode(f"{user}:{pw}".encode()).decode()

def api_get(path):
    req = urllib.request.Request(f"{base}{path}", headers={"Authorization": auth_hdr})
    with urllib.request.urlopen(req, timeout=10) as resp:
        return json.loads(resp.read().decode())

projects = api_get("/projects")
proj = next((p for p in projects if p.get("name") == project_name), None)
if not proj:
    print(f"ERROR: Project '{project_name}' not found", file=sys.stderr)
    sys.exit(3)

nodes = api_get(f"/projects/{proj['project_id']}/nodes")
expected = ["nat0", "sensor", "ovs-br1", "vyos-r1", "frr-core", "vyos-r2", "wkstn1", "wkstn2", "c2srv"]
by_name = {n["name"]: n for n in nodes}

missing = []
not_started = []
print(f"Project: {proj['name']} (status={proj.get('status')}, nodes={len(nodes)})")
for name in expected:
    n = by_name.get(name)
    if not n:
        missing.append(name)
        print(f"  MISSING: {name}")
    else:
        st = n.get("status")
        ntype = n.get("node_type")
        print(f"  {name:10s} type={ntype:10s} status={st}")
        if st != "started":
            not_started.append(f"{name}={st}")

if missing or not_started:
    if missing:
        print(f"ERROR: Missing nodes: {', '.join(missing)}", file=sys.stderr)
    if not_started:
        print(f"ERROR: Nodes not started: {', '.join(not_started)}", file=sys.stderr)
    sys.exit(1)
PYEOF
)"
GNS3_RC=$?
printf "%s\n" "$GNS3_CHECK_OUT"
if [[ $GNS3_RC -eq 0 ]]; then
  pass "GNS3 project '$GNS3_PROJECT_NAME' has all 9 nodes started"
else
  fail "GNS3 project/node check failed (rc=$GNS3_RC)"
fi

# 2. Verify SSH connectivity to sensor
if load_sensor_ip && ssh_sensor "hostname" >/tmp/test01_sensor_host.txt 2>&1; then
  pass "SSH to sensor ($SENSOR_IP) succeeded (hostname=$(tr -d '\r\n' </tmp/test01_sensor_host.txt))"
else
  fail "Cannot SSH to sensor (${SENSOR_IP:-unset})"
  print_summary "test_01_topology"
  exit 1
fi

# 3. Verify vyos-r1 OSPF FULL & route to 198.51.100.0/24 via sensor (.venv netmiko)
info "Checking vyos-r1 (10.20.0.1) OSPF neighbor & routing table..."
VYOS_R1_OUT="$(ssh_sensor "LAB_DEVICE_PASSWORD='$LAB_DEVICE_PASSWORD' ~/rita-lab/.venv/bin/python - <<'PYEOF'
import os, sys
from netmiko import ConnectHandler

conn = ConnectHandler(
    device_type='vyos',
    host='10.20.0.1',
    username='vyos',
    password=os.environ.get('LAB_DEVICE_PASSWORD', 'ChangeMe-Lab-Passw0rd'),
    conn_timeout=15,
)
ospf = conn.send_command('show ip ospf neighbor')
route = conn.send_command('show ip route 198.51.100.0/24')
conn.disconnect()
print('--- vyos-r1: show ip ospf neighbor ---')
print(ospf)
print('--- vyos-r1: show ip route 198.51.100.0/24 ---')
print(route)
ok_ospf = ('Full' in ospf or 'FULL' in ospf) and ('10.12.0.2' in ospf or '10.255.0.2' in ospf)
ok_route = '198.51.100.0/24' in route and '10.12.0.2' in route
sys.exit(0 if (ok_ospf and ok_route) else 1)
PYEOF
" 2>&1)"
VYOS_R1_RC=$?
printf "%s\n" "$VYOS_R1_OUT"
if [[ $VYOS_R1_RC -eq 0 ]]; then
  pass "vyos-r1 OSPF neighbor FULL with frr-core and learned 198.51.100.0/24"
else
  fail "vyos-r1 OSPF/route verification failed"
fi

# 4. Verify frr-core OSPF FULL + eBGP Established
info "Checking frr-core (10.12.0.2) OSPF neighbor & eBGP summary..."
FRR_OUT="$(ssh_sensor "ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o BatchMode=yes -o ConnectTimeout=10 netops@10.12.0.2 '
echo \"--- frr-core: show ip ospf neighbor ---\"
sudo vtysh -c \"show ip ospf neighbor\"
echo \"--- frr-core: show bgp summary ---\"
sudo vtysh -c \"show bgp summary\"
'" 2>&1)"
printf "%s\n" "$FRR_OUT"
if printf "%s\n" "$FRR_OUT" | grep -Eqi 'Full' \
   && printf "%s\n" "$FRR_OUT" | grep -Eq '10\.23\.0\.2[[:space:]]+4[[:space:]]+65002'; then
  if printf "%s\n" "$FRR_OUT" | grep -E '10\.23\.0\.2[[:space:]]+4[[:space:]]+65002' | grep -Eqi 'Idle|Active|Connect|OpenSent|OpenConfirm|Never'; then
    fail "frr-core eBGP peer 10.23.0.2 is NOT Established"
  else
    pass "frr-core OSPF FULL and eBGP Established with vyos-r2 (10.23.0.2 AS 65002)"
  fi
else
  fail "frr-core OSPF FULL / eBGP Established check failed"
fi

# 5. Verify vyos-r2 eBGP Established & advertising 198.51.100.0/24
info "Checking vyos-r2 (10.23.0.2) eBGP summary & advertised prefix 198.51.100.0/24..."
VYOS_R2_OUT="$(ssh_sensor "LAB_DEVICE_PASSWORD='$LAB_DEVICE_PASSWORD' ~/rita-lab/.venv/bin/python - <<'PYEOF'
import os, re, sys
from netmiko import ConnectHandler

conn = ConnectHandler(
    device_type='vyos',
    host='10.23.0.2',
    username='vyos',
    password=os.environ.get('LAB_DEVICE_PASSWORD', 'ChangeMe-Lab-Passw0rd'),
    conn_timeout=15,
)
bgp_sum = conn.send_command('show bgp summary')
bgp_tbl = conn.send_command('show bgp ipv4 unicast')
conn.disconnect()
print('--- vyos-r2: show bgp summary ---')
print(bgp_sum)
print('--- vyos-r2: show bgp ipv4 unicast ---')
print(bgp_tbl)

peer_line = [ln for ln in bgp_sum.splitlines() if '10.23.0.1' in ln and '65001' in ln]
bad_states = ('Idle', 'Active', 'Connect', 'OpenSent', 'OpenConfirm')
ok_peer = bool(peer_line) and not any(st in peer_line[0] for st in bad_states)
ok_pfx = '198.51.100.0/24' in bgp_tbl
sys.exit(0 if (ok_peer and ok_pfx) else 1)
PYEOF
" 2>&1)"
VYOS_R2_RC=$?
printf "%s\n" "$VYOS_R2_OUT"
if [[ $VYOS_R2_RC -eq 0 ]]; then
  pass "vyos-r2 eBGP Established with frr-core (AS 65001) and advertising 198.51.100.0/24"
else
  fail "vyos-r2 eBGP / prefix advertisement check failed"
fi

# 6. DNS & HTTP reachability from wkstn1 (10.20.0.10) and wkstn2 (10.20.0.20)
for host_pair in "wkstn1:10.20.0.10" "wkstn2:10.20.0.20"; do
  hname="${host_pair%%:*}"
  hip="${host_pair##*:}"
  info "Testing DNS & HTTP reachability from $hname ($hip) to all 3 c2srv RFC 5737 IPs..."
  HOST_OUT="$(ssh_sensor "ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o BatchMode=yes -o ConnectTimeout=10 netops@${hip} '
set -e
echo \"DNS cdn-sync.telemetry-lab.example -> \$(getent ahostsv4 cdn-sync.telemetry-lab.example | awk \"{print \\\$1; exit}\")\"
echo \"DNS portal.corp-lab.example        -> \$(getent ahostsv4 portal.corp-lab.example | awk \"{print \\\$1; exit}\")\"
echo \"DNS updates.corp-lab.example       -> \$(getent ahostsv4 updates.corp-lab.example | awk \"{print \\\$1; exit}\")\"

c1=\$(curl -sS -m 5 -o /dev/null -w \"%{http_code}\" \"http://cdn-sync.telemetry-lab.example:8080/api/v1/checkin?host=${hname}&seq=0\")
c2=\$(curl -sS -m 5 -o /dev/null -w \"%{http_code}\" \"http://portal.corp-lab.example/\")
c3=\$(curl -sS -m 5 -o /dev/null -w \"%{http_code}\" \"http://updates.corp-lab.example/dists/noble/InRelease\")
echo \"HTTP 198.51.100.10:8080 (cdn-sync) = \$c1\"
echo \"HTTP 198.51.100.20:80   (portal)   = \$c2\"
echo \"HTTP 198.51.100.30:80   (updates)  = \$c3\"
test \"\$c1\" = \"200\"
test \"\$c2\" = \"200\"
test \"\$c3\" = \"200\"
'" 2>&1)"
  HOST_RC=$?
  printf "%s\n" "$HOST_OUT"
  if [[ $HOST_RC -eq 0 ]] \
     && printf "%s\n" "$HOST_OUT" | grep -q '198.51.100.10' \
     && printf "%s\n" "$HOST_OUT" | grep -q '198.51.100.20' \
     && printf "%s\n" "$HOST_OUT" | grep -q '198.51.100.30'; then
    pass "$hname resolved all 3 lab FQDNs and received HTTP 200 from all 3 RFC 5737 vhosts"
  else
    fail "$hname DNS/HTTP reachability check failed"
  fi
done

# 7. Verify traffic and server services are active
info "Checking systemd services on wkstn1, wkstn2, and c2srv..."
SVC_OUT="$(ssh_sensor '
for spec in \
  "10.20.0.10:lab-beacon.service" \
  "10.20.0.10:lab-normal.service" \
  "10.20.0.20:lab-benign-periodic.service" \
  "10.20.0.20:lab-normal.service" \
  "198.51.100.20:nginx" \
  "198.51.100.20:dnsmasq"; do
  ip="${spec%%:*}"
  svc="${spec##*:}"
  st=$(ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o BatchMode=yes -o ConnectTimeout=8 netops@"$ip" "systemctl is-active $svc" 2>/dev/null || true)
  printf "  %-14s %-28s %s\n" "$ip" "$svc" "${st:-unknown}"
  if [ "$st" != "active" ]; then
    BAD=1
  fi
done
exit "${BAD:-0}"
' 2>&1)"
SVC_RC=$?
printf "%s\n" "$SVC_OUT"
if [[ $SVC_RC -eq 0 ]]; then
  pass "All traffic generator and server systemd services are active"
else
  fail "One or more traffic/server systemd services are not active"
fi

print_summary "test_01_topology"
