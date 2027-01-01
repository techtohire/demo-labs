#!/usr/bin/env bash
# scripts/run_demo_steps.sh — Step-by-step Cisco IOS XRd 26.1.1 MPLS L3VPN walkthrough & verification.
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LAB_DIR="$(dirname "$SCRIPT_DIR")"
cd "$LAB_DIR"

SSH_OPTS="-o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR"

echo "=== STEP 1: Verify BGP-free P-Core (zero 10.99.x.x customer routes) & LDP labels ==="
sshpass -p 'clab@123' ssh $SSH_OPTS clab@172.31.140.12 "show route ipv4"
sshpass -p 'clab@123' ssh $SSH_OPTS clab@172.31.140.12 "show mpls forwarding"

echo "=== STEP 2: Prove overlapping-IP multi-tenancy (IDENTICAL 10.99.1.10 -> 10.99.2.10 returns different banners!) ==="
echo -n "Tenant-Red-A  (10.99.1.10) -> "; docker exec clab-ag-iosxr-mpls-l3vpn-tenant-red-a  curl -s --max-time 3 http://10.99.2.10
echo -n "Tenant-Blue-A (10.99.1.10) -> "; docker exec clab-ag-iosxr-mpls-l3vpn-tenant-blue-a curl -s --max-time 3 http://10.99.2.10

echo "=== STEP 3: Inspect PE-1 VPNv4 labels & MPLS label stack ==="
sshpass -p 'clab@123' ssh $SSH_OPTS clab@172.31.140.11 "show bgp vpnv4 unicast labels"

echo "=== STEP 4: Run automated 5-check verification ==="
python3 scripts/verify.py
echo "Done! To tear down later: sudo containerlab destroy -t configs/topology.clab.yml --cleanup"
