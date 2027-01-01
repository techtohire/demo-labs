#!/usr/bin/env bash
# scripts/setup_lab.sh — Replicate the 7-node Cisco IOS XRd 26.1.1 MPLS L3VPN lab from scratch.
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LAB_DIR="$(dirname "$SCRIPT_DIR")"

echo "[1/5] Loading Linux kernel MPLS modules..."
sudo modprobe mpls_router mpls_iptunnel mpls_gso

echo "[2/5] Deploying 7-node Containerlab topology (3x Cisco IOS XRd 26.1.1 + 4 overlapping-IP tenant hosts)..."
sudo containerlab deploy -t "$LAB_DIR/configs/topology.clab.yml" --reconfigure

echo "[3/5] Starting distinct HTTP tenant banners on Tenant-Red-B & Tenant-Blue-B (both 10.99.2.10:80)..."
docker exec -d clab-ag-iosxr-mpls-l3vpn-tenant-red-b sh -c "mkdir -p /srv/http && printf 'TENANT_RED_SITE_B\n' > /srv/http/index.html && python3 -m http.server 80 --directory /srv/http"
docker exec -d clab-ag-iosxr-mpls-l3vpn-tenant-blue-b sh -c "mkdir -p /srv/http && printf 'TENANT_BLUE_SITE_B\n' > /srv/http/index.html && python3 -m http.server 80 --directory /srv/http"

echo "[4/5] Waiting for IOS XRd 26.1.1 SSH readiness & committing PE-1, P-Core, PE-2 configs..."
for pair in "172.31.140.11:pe1-iosxr.cfg" "172.31.140.12:p-core-iosxr.cfg" "172.31.140.13:pe2-iosxr.cfg"; do
  IP="${pair%%:*}"
  CFG="${pair##*:}"
  for _ in $(seq 1 45); do
    if sshpass -p 'clab@123' ssh -o ConnectTimeout=4 -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR "clab@$IP" "show version | include Version" >/dev/null 2>&1; then
      break
    fi
    sleep 2
  done
  { echo "configure"; cat "$LAB_DIR/configs/$CFG"; echo "commit"; echo "end"; echo "exit"; } | \
    sshpass -p 'clab@123' ssh -tt -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR "clab@$IP" >/dev/null 2>&1 || true
  echo "  Committed $CFG onto $IP"
done

echo "[5/5] Waiting for MPLS LDP + MP-BGP VPNv4 convergence across both overlapping VRFs..."
for _ in $(seq 1 35); do
  R=$(docker exec clab-ag-iosxr-mpls-l3vpn-tenant-red-a curl -s --max-time 2 http://10.99.2.10 || true)
  B=$(docker exec clab-ag-iosxr-mpls-l3vpn-tenant-blue-a curl -s --max-time 2 http://10.99.2.10 || true)
  if [[ "$R" == *"TENANT_RED_SITE_B"* && "$B" == *"TENANT_BLUE_SITE_B"* ]]; then
    echo "READY: Both overlapping-IP tenants converged (RED=$R | BLUE=$B) across BGP-free MPLS P-Core!"
    exit 0
  fi
  sleep 3
done
echo "WARNING: Tenants not yet converged — check 'show bgp vpnv4 unicast labels' on PE-1 (172.31.140.11)."
