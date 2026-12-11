#!/usr/bin/env bash
# Verify OpenNMS Horizon safe-lab isolation:
# 1. Official OpenNMS Horizon packages installed
# 2. Web UI bound strictly to loopback (127.0.0.1:8980) and returning HTTP 200
# 3. UFW active and blocking 8980/tcp on non-loopback interfaces
# 4. Discovery range limited strictly to lab-only bridge 10.77.0.11 - 10.77.0.14
set -eu

PASS=0
FAIL=0

check() {
  local name="$1"; shift
  if eval "$*" >/dev/null 2>&1; then
    echo "PASS: $name"
    PASS=$((PASS + 1))
  else
    echo "FAIL: $name"
    FAIL=$((FAIL + 1))
  fi
}

echo "=== OpenNMS Horizon Safe-Lab Verification ==="
echo "--- 1. Official Packages ---"
dpkg -l 'opennms' 'opennms-webapp-jetty' 'jrrd2' | awk '/^ii/{print $2, $3}'
check "Official opennms package installed" "dpkg-query -W -f='\${Status}\n' opennms | grep -q 'install ok installed'"
check "Official opennms apt source configured" "grep -q 'debian.opennms.org' /etc/apt/sources.list.d/opennms.list"

echo "--- 2. Loopback-Only Web UI Listener (127.0.0.1:8980) ---"
LISTEN_LINE=$(sudo ss -tlnp | grep ':8980 ' || true)
echo "$LISTEN_LINE"
check "Port 8980 bound strictly to 127.0.0.1" "echo '$LISTEN_LINE' | grep -q '127\.0\.0\.1:8980' && ! echo '$LISTEN_LINE' | grep -qE '0\.0\.0\.0:8980|\*:8980'"
HTTP_CODE=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8980/opennms/login.jsp || true)
check "Web UI returns HTTP 200 on loopback (got $HTTP_CODE)" "test '$HTTP_CODE' = '200'"

echo "--- 3. Defense-in-Depth UFW Firewall ---"
sudo ufw status
check "UFW is active" "sudo ufw status | grep -q 'Status: active'"
check "UFW denies 8980/tcp on eth0" "sudo ufw status | grep -q '8980/tcp on eth0.*DENY'"

echo "--- 4. Lab-Only Bridge & Discovery Scope (10.77.0.11 - 10.77.0.14) ---"
ip -br addr show br-lab
ip netns list
sudo cat /opt/opennms/etc/discovery-configuration.xml
check "Discovery begins at 10.77.0.11" "sudo grep -q '<begin>10.77.0.11</begin>' /opt/opennms/etc/discovery-configuration.xml"
check "Discovery ends at 10.77.0.14" "sudo grep -q '<end>10.77.0.14</end>' /opt/opennms/etc/discovery-configuration.xml"
check "IPv4 forwarding disabled (net.ipv4.ip_forward=0)" "test \"\$(sysctl -n net.ipv4.ip_forward)\" = '0'"

echo "=== Summary: ${PASS} passed, ${FAIL} failed ==="
test "$FAIL" -eq 0
