#!/usr/bin/env bash
# 4-Layer gNMI CLI Verification & Hands-On gnmic Playbook
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "=== Offline Check: Verify Router TLS Configs, gnmic YAML, PathElem & Subscribe Flow ==="
python3 "${SCRIPT_DIR}/pygnmi/gnmi_config_and_sub.py" --self-test

cat <<'EOF'

=== Live Lab gnmic Commands (Replace TARGET with your Arista cEOS / FRR / IOS XR Lab) ===
# Layer 1: Capabilities RPC — Discover supported OpenConfig YANG models & encodings
gnmic -a 10.255.0.1:6030 -u netops-gnmi -p "$GNMI_PASSWORD" --tls-ca corp-ca.crt capabilities

# Layer 2: Get RPC — Point-in-time read of interface operational state & 64-bit counters
gnmic -a 10.255.0.1:6030 -u netops-gnmi -p "$GNMI_PASSWORD" --tls-ca corp-ca.crt \
  get --encoding json_ietf --path '/interfaces/interface[name=Ethernet1]/state'

# Layer 3: Set RPC — Atomic transactional config update (Description + MTU 9000)
gnmic -a 10.255.0.1:6030 -u netops-gnmi -p "$GNMI_PASSWORD" --tls-ca corp-ca.crt \
  set --encoding json_ietf \
  --update-path '/interfaces/interface[name=Ethernet1]/config/description' --update-value 'UPLINK-TO-SPINE1' \
  --update-path '/interfaces/interface[name=Ethernet1]/config/mtu' --update-value 9000

# Layer 4: Subscribe RPC — Run dual ON_CHANGE (BGP/link flaps) + 10s SAMPLE counters
gnmic --config gnmic/gnmic-subscribe.yaml subscribe
EOF
