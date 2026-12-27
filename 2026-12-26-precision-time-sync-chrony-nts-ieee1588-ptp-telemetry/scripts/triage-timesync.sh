#!/usr/bin/env bash
# 4-Layer Precision Time Sync (Chrony NTS & IEEE 1588 PTP) CLI Triage Playbook
set -euo pipefail

echo "=== Running Offline Chrony NTS & IEEE 1588 PTP Auditor + BMCA Simulator ==="
python3 "$(dirname "$0")/time_sync_auditor.py" --self-test

cat <<'EOF'

=== Live Linux 4-Layer Time-Sync Diagnostics ===
# Layer 1: Verify NIC Hardware PTP Clock (PHC) Support Before Enabling PTP
ethtool -T eth0 | grep -E 'PTP Hardware Clock|hardware-transmit|hardware-receive'

# Layer 2: Audit Chrony Tracking, Offset, Stratum & RFC 8915 NTS Authentication
chronyc tracking
chronyc sources -v
chronyc -N authdata

# Layer 3: Inspect Live IEEE 1588 PTP Grandmaster, Steps Removed & Port State
sudo pmc -u -b 0 'GET CURRENT_DATA_SET' 'GET TIME_STATUS_NP' 'GET PORT_DATA_SET'

# Layer 4: Query Prometheus node_exporter Time-Sync Offset & Sync Status SLOs
curl -s http://localhost:9100/metrics | grep -E '^node_timex_(sync_status|offset_seconds|maxerror_seconds)'
EOF
