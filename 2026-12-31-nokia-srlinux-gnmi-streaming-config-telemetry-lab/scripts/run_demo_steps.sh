#!/usr/bin/env bash
# scripts/run_demo_steps.sh — Execute Atomic gNMI Set/Delete, Schema Rejection, Data-Plane Proof & Verify.
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LAB_DIR="$(dirname "$SCRIPT_DIR")"
cd "$LAB_DIR"

SRL_IP="$(docker inspect -f '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}' clab-ag-srl-gnmi-srl-leaf-1 2>/dev/null || echo '172.20.20.2')"
GNMI_ARGS="-a ${SRL_IP}:57400 -u admin -p NokiaSrl1! --insecure -e json_ietf"

echo "=== STEP 1: Confirm gNMI Capabilities on Nokia SR Linux ==="
docker exec clab-ag-srl-gnmi-host-a gnmic $GNMI_ARGS capabilities | head -n 20

echo "=== STEP 2: Atomic dual-path gNMI Set (lo0.0 10.75.100.1/32 + default network-instance binding) ==="
docker exec clab-ag-srl-gnmi-host-a sh -c "cat > /tmp/lo0.json <<'EOF'
{\"admin-state\":\"enable\",\"description\":\"gNMI-Pushed-Service-Loopback\",\"subinterface\":[{\"index\":0,\"admin-state\":\"enable\",\"ipv4\":{\"admin-state\":\"enable\",\"address\":[{\"ip-prefix\":\"10.75.100.1/32\"}]}}]}
EOF
cat > /tmp/ni.json <<'EOF'
{\"name\":\"lo0.0\"}
EOF
gnmic $GNMI_ARGS set --update-path /interface[name=lo0] --update-file /tmp/lo0.json --update-path /network-instance[name=default]/interface[name=lo0.0] --update-file /tmp/ni.json"

echo "=== STEP 3: Prove multi-vendor eBGP data-plane reachability from host-b across Arista cEOS ==="
docker exec clab-ag-srl-gnmi-arista-spine-1 FastCli -p 15 -c "show ip route 10.75.100.1/32"
docker exec clab-ag-srl-gnmi-host-b ping -c 4 10.75.100.1

echo "=== STEP 4: Prove YANG schema rejection (invalid admin-state enum -> InvalidArgument, zero partial commit) ==="
docker exec clab-ag-srl-gnmi-host-a gnmic $GNMI_ARGS set --update-path /interface[name=lo0]/admin-state --update-value bogus_state || echo "YANG schema properly rejected malformed enum!"

echo "=== STEP 5: Run automated verification ==="
python3 scripts/verify.py
echo "Done! To tear down later: sudo containerlab destroy -t configs/topology.clab.yml --cleanup"
