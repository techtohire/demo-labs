#!/bin/sh
set -eu

# Configure loopback address
ip addr add "${LOOPBACK_IP}/32" dev lo 2>/dev/null || true

# Enable kernel MPLS if the host kernel has mpls_router loaded
if [ -d /proc/sys/net/mpls ]; then
  sysctl -w net.mpls.platform_labels=1048575 >/dev/null 2>&1 || true
  sysctl -w net.mpls.conf.lo.input=1 >/dev/null 2>&1 || true
  echo "[${ROUTER_NAME}] Kernel MPLS detected and enabled."
else
  echo "[${ROUTER_NAME}] NOTE: /proc/sys/net/mpls not present on host kernel; running FRR SR control plane."
fi

cat > /etc/frr/vtysh.conf <<EOF
service integrated-vtysh-config
EOF
chown frr:frr /etc/frr/vtysh.conf
chmod 640 /etc/frr/vtysh.conf

cat > /etc/frr/frr.conf <<EOF
frr defaults traditional
hostname ${ROUTER_NAME}
log syslog informational
!
interface lo
 ip address ${LOOPBACK_IP}/32
 ip router isis CORE
 isis passive
exit
!
EOF

for iface in $(ls /sys/class/net | grep '^eth' | sort); do
  ipv4=$(ip -4 -o addr show dev "$iface" | awk '{print $4}' | head -n1)
  [ -z "$ipv4" ] && continue

  if [ -d /proc/sys/net/mpls ]; then
    sysctl -w "net.mpls.conf.${iface}.input=1" >/dev/null 2>&1 || true
  fi
  sysctl -w "net.ipv4.conf.${iface}.rp_filter=0" >/dev/null 2>&1 || true

  is_lan=0
  if [ -n "${LAN_SUBNET:-}" ]; then
    case "$ipv4" in
      "${LAN_SUBNET}"*) is_lan=1 ;;
    esac
  fi

  if [ "$is_lan" -eq 1 ]; then
    cat >> /etc/frr/frr.conf <<EOF
interface ${iface}
 ip router isis CORE
 isis passive
exit
!
EOF
  else
    cat >> /etc/frr/frr.conf <<EOF
interface ${iface}
 ip router isis CORE
 isis network point-to-point
 isis metric 10
 isis fast-reroute ti-lfa
exit
!
EOF
  fi
done

cat >> /etc/frr/frr.conf <<EOF
router isis CORE
 is-type level-2-only
 net ${ISIS_NET}
 metric-style wide
 segment-routing on
 segment-routing global-block 16000 23999
 segment-routing node-msd 16
 segment-routing prefix ${LOOPBACK_IP}/32 index ${PREFIX_SID_INDEX}
exit
!
line vty
!
EOF

chown frr:frr /etc/frr/frr.conf
chmod 640 /etc/frr/frr.conf

exec /usr/lib/frr/docker-start
