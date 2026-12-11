#!/usr/bin/env bash
# Automated verification for the static Linux kernel VXLAN dissection lab.
# Proves:
#   1. Idempotent setup works cleanly when run twice.
#   2. Both VTEPs have vxlan10100 configured with VNI 10100 and UDP dstport 4789.
#   3. Overlay ICMP traffic passes bidirectionally across the VXLAN tunnel.
#   4. Data-plane MAC learning populates the remote peer MAC in the VXLAN FDB.
#   5. Underlay tcpdump and tshark captures observe real VXLAN frames on UDP port 4789 with VNI 10100.
set -euo pipefail

LAB_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "${LAB_DIR}"

echo "============================================================"
echo "VXLAN Packet Dissection Lab — Automated Test Suite"
echo "============================================================"

echo "[1/5] Running idempotent setup twice..."
bash "${LAB_DIR}/setup.sh"
bash "${LAB_DIR}/setup.sh"

echo ""
echo "[2/5] Verifying VXLAN interface parameters on vtep1 and vtep2..."
VTEP1_LINK="$(docker compose exec -T vtep1 ip -d link show vxlan10100)"
VTEP2_LINK="$(docker compose exec -T vtep2 ip -d link show vxlan10100)"
echo "${VTEP1_LINK}"
echo "${VTEP2_LINK}"
echo "${VTEP1_LINK}" | grep -q "vxlan id 10100"
echo "${VTEP1_LINK}" | grep -q "dstport 4789"
echo "${VTEP2_LINK}" | grep -q "vxlan id 10100"
echo "${VTEP2_LINK}" | grep -q "dstport 4789"
echo "PASS: Both VTEPs use VNI 10100 and RFC 7348 UDP dstport 4789."

echo ""
echo "[3/5] Capturing underlay VXLAN frames (UDP 4789) while pinging across overlay..."
docker compose exec -T vtep1 rm -f /tmp/vxlan-capture.pcap /tmp/tcpdump.log
docker compose exec -d vtep1 sh -c \
  'tcpdump -i eth0 -nn -vv -e -c 14 -w /tmp/vxlan-capture.pcap "udp port 4789" >/tmp/tcpdump.log 2>&1'
sleep 1

echo "--- Ping vtep1 (10.100.0.11) -> vtep2 (10.100.0.12) ---"
docker compose exec -T vtep1 ping -c 4 -W 2 10.100.0.12

echo "--- Ping vtep2 (10.100.0.12) -> vtep1 (10.100.0.11) ---"
docker compose exec -T vtep2 ping -c 2 -W 2 10.100.0.11
sleep 1

echo ""
echo "[4/5] Verifying flood-and-learn data-plane FDB on vtep1 and vtep2..."
FDB1="$(docker compose exec -T vtep1 bridge fdb show dev vxlan10100)"
FDB2="$(docker compose exec -T vtep2 bridge fdb show dev vxlan10100)"
echo "--- vtep1 FDB ---"
echo "${FDB1}"
echo "--- vtep2 FDB ---"
echo "${FDB2}"
echo "${FDB1}" | grep -q "00:00:00:00:00:00 dst 172.30.10.12"
echo "${FDB1}" | grep -qi "02:00:00:00:01:12 dst 172.30.10.12"
echo "${FDB2}" | grep -q "00:00:00:00:00:00 dst 172.30.10.11"
echo "${FDB2}" | grep -qi "02:00:00:00:01:11 dst 172.30.10.11"
echo "PASS: Static BUM replication entries and data-plane-learned remote MACs verified."

echo ""
echo "[5/5] Dissecting captured underlay frames with tcpdump and tshark..."
TCPDUMP_OUT="$(docker compose exec -T vtep1 tcpdump -r /tmp/vxlan-capture.pcap -nn -vv -e)"
echo "--- Observed tcpdump output ---"
echo "${TCPDUMP_OUT}"

echo "${TCPDUMP_OUT}" | grep -q "\.4789:"
echo "${TCPDUMP_OUT}" | grep -q "VXLAN, flags \[I\] (0x08), vni 10100"
echo "${TCPDUMP_OUT}" | grep -q "172\.30\.10\.11"
echo "${TCPDUMP_OUT}" | grep -q "172\.30\.10\.12"
echo "${TCPDUMP_OUT}" | grep -q "10\.100\.0\.11"
echo "${TCPDUMP_OUT}" | grep -q "10\.100\.0\.12"
echo "${TCPDUMP_OUT}" | grep -q "ICMP echo request"
echo "${TCPDUMP_OUT}" | grep -q "ICMP echo reply"

TSHARK_OUT="$(docker compose exec -T vtep1 tshark -r /tmp/vxlan-capture.pcap -T fields \
  -e frame.number -e frame.len -e eth.src -e eth.dst -e ip.src -e ip.dst \
  -e udp.srcport -e udp.dstport -e vxlan.flags -e vxlan.vni)"
echo "--- Observed tshark field summary ---"
echo "frame | len | outer_eth_src -> outer_eth_dst | outer_ip_src -> outer_ip_dst | udp_src -> udp_dst | vxlan_flags | vni"
echo "${TSHARK_OUT}"
echo "${TSHARK_OUT}" | grep -q $'\t4789\t'
echo "${TSHARK_OUT}" | grep -q $'\t10100$'

echo ""
echo "ALL TESTS PASSED: Static kernel VXLAN tunnel passed traffic and underlay capture verified VNI 10100 on UDP port 4789."
