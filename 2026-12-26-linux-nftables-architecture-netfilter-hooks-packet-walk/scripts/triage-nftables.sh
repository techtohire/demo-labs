#!/usr/bin/env bash
# 4-Layer Linux nftables Verification, Live Packet Tracing & Anti-Lockout Playbook
# NOTE: Read-only cheatsheet & local offline verifier. Run live nft commands on your lab VM with sudo.
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "=== Offline Check: Audit .nft files & simulate 4 Netfilter packet walks ==="
python3 "${SCRIPT_DIR}/nft_ruleset_verifier.py" --self-test

cat <<'EOF'

=== Live Linux Lab Commands (Run on Your Test Linux VM) ===
# Layer 1: Dry-run syntax check BEFORE loading into kernel (never touches live traffic!)
sudo nft -c -f nftables/router-firewall.nft

# Layer 2: Safe remote SSH apply with automatic 60-second rollback dead-man's switch!
sudo systemd-run --on-active=60s --unit=nft-rollback /usr/sbin/nft -f /etc/nftables.conf.bak
sudo nft -f nftables/router-firewall.nft
# Verify SSH still works, then cancel rollback timer: sudo systemctl stop nft-rollback.timer

# Layer 3: Dump full active ruleset WITH rule handles & live hit counters
sudo nft list ruleset -a
sudo nft list set inet firewall blocked_ips

# Layer 4: Live packet tracing through EVERY Netfilter hook, chain & rule!
sudo nft add rule inet firewall input ip saddr 10.99.0.15 meta nftrace set 1
sudo nft monitor trace
EOF
