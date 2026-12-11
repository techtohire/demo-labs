#!/bin/sh
set -eu

# Trigger AF_MPLS autoload if kernel module is not yet active
python3 -c "import socket
try:
    socket.socket(28, socket.SOCK_RAW, 0)
except OSError:
    pass" 2>/dev/null || true

# Enable IPv4 forwarding, rp_filter relaxed for MPLS/VRF, and MPLS platform labels
sysctl -w net.ipv4.ip_forward=1 >/dev/null
sysctl -w net.ipv4.conf.all.rp_filter=0 >/dev/null
sysctl -w net.ipv4.conf.default.rp_filter=0 >/dev/null
sysctl -w net.mpls.platform_labels=100000 >/dev/null
sysctl -w net.mpls.conf.lo.input=1 >/dev/null

# Add router loopback /32
if [ -n "${LOOPBACK_IP:-}" ]; then
  ip addr replace "${LOOPBACK_IP}" dev lo
fi

# Helper: find interface name by IPv4 address
find_if_by_ip() {
  ip -4 -o addr show | awk -v target="$1" '$4 ~ ("^" target "/") {print $2; exit}'
}

# Enable MPLS input on core interfaces and build interface blocks
LDP_IF_LINES=""
OSPF_IF_LINES=""
for ipaddr in ${CORE_IF_IPS:-}; do
  ifname="$(find_if_by_ip "$ipaddr")"
  if [ -n "$ifname" ]; then
    sysctl -w "net.mpls.conf.${ifname}.input=1" >/dev/null
    sysctl -w "net.ipv4.conf.${ifname}.rp_filter=0" >/dev/null
    LDP_IF_LINES="${LDP_IF_LINES}  interface ${ifname}\n  exit\n"
    OSPF_IF_LINES="${OSPF_IF_LINES}interface ${ifname}\n ip ospf network point-to-point\nexit\n!\n"
  fi
done

# Configure VRF vrf-alpha on PE routers
if [ -n "${VRF_ALPHA_IF_IP:-}" ]; then
  ip link add vrf-alpha type vrf table "${VRF_ALPHA_TABLE:-100}" 2>/dev/null || true
  ip link set dev vrf-alpha up
  sysctl -w net.mpls.conf.vrf-alpha.input=1 >/dev/null || true
  sysctl -w net.ipv4.conf.vrf-alpha.rp_filter=0 >/dev/null || true
  cust_if="$(find_if_by_ip "${VRF_ALPHA_IF_IP}")"
  if [ -n "$cust_if" ]; then
    ip link set dev "$cust_if" master vrf-alpha
    sysctl -w "net.ipv4.conf.${cust_if}.rp_filter=0" >/dev/null || true
  fi
fi

# Configure second VRF vrf-beta on PE2 to demonstrate overlapping prefix with distinct RD
if [ -n "${VRF_BETA_PREFIX:-}" ]; then
  ip link add vrf-beta type vrf table "${VRF_BETA_TABLE:-200}" 2>/dev/null || true
  ip link set dev vrf-beta up
  ip link add dummy-beta type dummy 2>/dev/null || true
  ip link set dev dummy-beta master vrf-beta
  ip link set dev dummy-beta up
  ip addr replace "${VRF_BETA_PREFIX}" dev dummy-beta
  sysctl -w net.mpls.conf.vrf-beta.input=1 >/dev/null || true
fi

# Render /etc/frr/frr.conf from template
awk -v ldp_ifs="$LDP_IF_LINES" -v ospf_ifs="$OSPF_IF_LINES" '{
  gsub(/__LDP_INTERFACES__/, ldp_ifs);
  gsub(/__OSPF_INTERFACES__/, ospf_ifs);
  print
}' /etc/frr/frr.conf.tmpl > /etc/frr/frr.conf
chown frr:frr /etc/frr/frr.conf
chmod 640 /etc/frr/frr.conf

exec /usr/lib/frr/docker-start
