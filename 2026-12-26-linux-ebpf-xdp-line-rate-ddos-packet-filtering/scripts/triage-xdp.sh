#!/usr/bin/env bash
# 4-Layer Linux eBPF XDP Compilation, Attachment & Live Counter Triage Playbook
set -euo pipefail

echo "=== Running Offline eBPF XDP C Source Audit & Packet Simulator ==="
python3 "$(dirname "$0")/xdp_verifier_sim.py" --self-test

cat <<'EOF'

=== Live Linux 4-Layer XDP Operational Commands ===
# Layer 1: Compile eBPF XDP Object With BTF Debug Info (clang -O2 -target bpf)
clang -O2 -g -Wall -target bpf -c scripts/xdp/xdp_ddos_drop.c -o xdp_ddos_drop.o

# Layer 2: Attach in Native Driver Mode (`xdpdrv` — NEVER leave `xdpgeneric` in prod!)
sudo ip link set dev eth0 xdpdrv obj xdp_ddos_drop.o sec xdp
ip -details link show dev eth0 | grep -i xdp

# Layer 3: Inspect Loaded BPF Program, Update Blocklist Map & Read Per-CPU Drop Counters
sudo bpftool prog show
sudo bpftool map dump name xdp_stats_map
# Add 198.51.100.77 (hex c6 33 64 4d) to blocked_ipv4_map live with zero reload:
sudo bpftool map update name blocked_ipv4_map key hex c6 33 64 4d value hex 01 00 00 00 00 00 00 00

# Layer 4: Verify NIC Driver XDP Drop Counters & Clean Rollback (`xdp off`)
ethtool -S eth0 | grep -i xdp
# Emergency instant detach:
sudo ip link set dev eth0 xdpdrv off
EOF
