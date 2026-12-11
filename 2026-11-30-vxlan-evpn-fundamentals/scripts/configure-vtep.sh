#!/usr/bin/env bash
# Idempotent per-container static Linux kernel VXLAN setup (flood-and-learn, NO EVPN).
# Configures a VNI 10100 tunnel over eth0 using standard RFC 7348 UDP destination port 4789.
set -euo pipefail

LOCAL_UNDERLAY_IP="${1:?Usage: configure-vtep.sh <local_underlay_ip> <peer_underlay_ip> <overlay_cidr> <overlay_mac>}"
PEER_UNDERLAY_IP="${2:?Missing peer_underlay_ip}"
OVERLAY_CIDR="${3:?Missing overlay_cidr}"
OVERLAY_MAC="${4:?Missing overlay_mac}"

VXLAN_DEV="vxlan10100"
VNI="10100"
DSTPORT="4789"
UNDERLAY_DEV="eth0"

if ip link show "${VXLAN_DEV}" >/dev/null 2>&1; then
  ip link set "${VXLAN_DEV}" down || true
  ip link delete "${VXLAN_DEV}"
fi

ip link add "${VXLAN_DEV}" type vxlan \
  id "${VNI}" \
  dev "${UNDERLAY_DEV}" \
  local "${LOCAL_UNDERLAY_IP}" \
  dstport "${DSTPORT}" \
  learning

ip link set dev "${VXLAN_DEV}" address "${OVERLAY_MAC}"
ip addr replace "${OVERLAY_CIDR}" dev "${VXLAN_DEV}"
ip link set dev "${VXLAN_DEV}" up

# Static head-end replication entry for BUM (Broadcast, Unknown unicast, Multicast) traffic.
# No BGP/EVPN control plane — unicast MACs are learned in the data plane when frames arrive.
bridge fdb append 00:00:00:00:00:00 dev "${VXLAN_DEV}" dst "${PEER_UNDERLAY_IP}"

echo "[$(hostname)] Configured ${VXLAN_DEV} (VNI ${VNI}, UDP dstport ${DSTPORT}, local ${LOCAL_UNDERLAY_IP}, BUM peer ${PEER_UNDERLAY_IP}, overlay ${OVERLAY_CIDR}, MAC ${OVERLAY_MAC})"
