#!/usr/bin/env bash
set -euo pipefail

MODE="${1:-status}"
NODES_JSON="${HOME}/pmacct-bgp-flow-qwen/data/gns3_nodes.json"

if [[ ! -f "$NODES_JSON" ]]; then
  echo "ERROR: $NODES_JSON not found. Run scripts/deploy_gns3_topology.py first." >&2
  exit 1
fi

EDGE=$(jq -r '.nodes["edge-rtr"].container_id' "$NODES_JSON")
PEER3=$(jq -r '.nodes["peer-as65003"].container_id' "$NODES_JSON")

wait_for_route_attrs() {
  local want_lp="$1"
  local want_comm="$2"
  local want_aspath="$3"
  for i in $(seq 1 20); do
    out=$(docker exec "$EDGE" vtysh -c "show bgp ipv4 unicast 203.0.113.0/24" 2>/dev/null || true)
    if grep -q "localpref ${want_lp}" <<< "$out" \
      && grep -q "Community: ${want_comm}" <<< "$out" \
      && grep -qE "^  ${want_aspath}$" <<< "$out"; then
      return 0
    fi
    sleep 1
  done
  echo "WARN: Timed out waiting for expected BGP attributes on edge-rtr (lp=${want_lp}, comm=${want_comm}, aspath=${want_aspath})" >&2
  docker exec "$EDGE" vtysh -c "show bgp ipv4 unicast 203.0.113.0/24" >&2
  return 1
}

case "$MODE" in
  apply)
    echo "[*] Applying LIVE BGP policy shift on peer-as65003 and edge-rtr..."
    docker exec "$PEER3" vtysh \
      -c "configure terminal" \
      -c "route-map RM-TO-EDGE-OUT permit 10" \
      -c "match ip address prefix-list PFX-LOCAL" \
      -c "set as-path prepend 65003 65003" \
      -c "set community 65003:299" \
      -c "set metric 20" \
      -c "end" \
      -c "write memory" >/dev/null

    docker exec "$EDGE" vtysh \
      -c "configure terminal" \
      -c "route-map RM-AS65003-IN permit 10" \
      -c "match ip address prefix-list PFX-AS65003" \
      -c "set local-preference 80" \
      -c "end" \
      -c "write memory" >/dev/null

    docker exec "$PEER3" vtysh -c "clear bgp ipv4 unicast 10.10.13.1 soft out" >/dev/null
    docker exec "$EDGE" vtysh -c "clear bgp ipv4 unicast 10.10.13.2 soft in" >/dev/null
    docker exec "$EDGE" vtysh -c "clear bgp ipv4 unicast 10.10.99.2 soft out" >/dev/null

    wait_for_route_attrs 80 "65003:299" "65003 65003 65003"
    echo "[+] Policy shift APPLIED and converged on edge-rtr -> collector:"
    docker exec "$EDGE" vtysh -c "show bgp ipv4 unicast 203.0.113.0/24"
    ;;

  revert)
    echo "[*] Reverting BGP policy to baseline on peer-as65003 and edge-rtr..."
    docker exec "$PEER3" vtysh \
      -c "configure terminal" \
      -c "route-map RM-TO-EDGE-OUT permit 10" \
      -c "match ip address prefix-list PFX-LOCAL" \
      -c "no set as-path prepend" \
      -c "set community 65003:200" \
      -c "set metric 20" \
      -c "end" \
      -c "write memory" >/dev/null

    docker exec "$EDGE" vtysh \
      -c "configure terminal" \
      -c "route-map RM-AS65003-IN permit 10" \
      -c "match ip address prefix-list PFX-AS65003" \
      -c "set local-preference 100" \
      -c "end" \
      -c "write memory" >/dev/null

    docker exec "$PEER3" vtysh -c "clear bgp ipv4 unicast 10.10.13.1 soft out" >/dev/null
    docker exec "$EDGE" vtysh -c "clear bgp ipv4 unicast 10.10.13.2 soft in" >/dev/null
    docker exec "$EDGE" vtysh -c "clear bgp ipv4 unicast 10.10.99.2 soft out" >/dev/null

    wait_for_route_attrs 100 "65003:200" "65003"
    echo "[+] Baseline BGP policy RESTORED on edge-rtr -> collector:"
    docker exec "$EDGE" vtysh -c "show bgp ipv4 unicast 203.0.113.0/24"
    ;;

  status)
    echo "=== edge-rtr BGP route for 203.0.113.0/24 ==="
    docker exec "$EDGE" vtysh -c "show bgp ipv4 unicast 203.0.113.0/24"
    ;;

  *)
    echo "Usage: $0 {apply|revert|status}" >&2
    exit 2
    ;;
esac
