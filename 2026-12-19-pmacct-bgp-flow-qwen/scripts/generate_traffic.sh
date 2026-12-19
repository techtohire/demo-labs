#!/usr/bin/env bash
set -euo pipefail

NODES_JSON="${HOME}/pmacct-bgp-flow-qwen/data/gns3_nodes.json"
CLI=$(jq -r '.nodes["client"].container_id' "$NODES_JSON")

TCP_HIGH="${TCP_HIGH:-10M}"
UDP_HIGH="${UDP_HIGH:-2M}"
TCP_MED="${TCP_MED:-2560K}"
UDP_MED="${UDP_MED:-512K}"

echo "[*] Driving real traffic from client (10.10.1.10):"
echo "    -> 198.51.100.10 (AS 65002): TCP ${TCP_HIGH} + UDP ${UDP_HIGH} + 10 ICMP"
docker exec "$CLI" iperf3 -c 198.51.100.10 -n "${TCP_HIGH}" >/dev/null
docker exec "$CLI" iperf3 -c 198.51.100.10 -u -b 20M -n "${UDP_HIGH}" >/dev/null
docker exec "$CLI" ping -c 10 -i 0.1 198.51.100.10 >/dev/null

echo "    -> 203.0.113.20 (AS 65003): TCP ${TCP_MED} + UDP ${UDP_MED} + 10 ICMP"
docker exec "$CLI" iperf3 -c 203.0.113.20 -n "${TCP_MED}" >/dev/null
docker exec "$CLI" iperf3 -c 203.0.113.20 -u -b 10M -n "${UDP_MED}" >/dev/null
docker exec "$CLI" ping -c 10 -i 0.1 203.0.113.20 >/dev/null

echo "[+] Live traffic burst complete."
