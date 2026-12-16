#!/usr/bin/env bash
# Demo Step 02: Verify Real Open vSwitch SPAN Mirror & Zeek Live Capture on eth2.
# Run on demo-lab: bash ~/rita-lab/demo/02_verify_ovs_mirror_and_zeek.sh

set -euo pipefail
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=lib_demo.sh
source "${SCRIPT_DIR}/lib_demo.sh"

banner "Step 02: Open vSwitch SPAN Mirror (ovs-br1) & Zeek 9.0.2 Live Capture"

step "1. Inspect the active Open vSwitch mirror 'zeek-span' on ovs-br1"
OVS_CID="$(docker ps --filter ancestor=gns3/openvswitch:latest -q | head -n1)"
run_cmd docker exec "${OVS_CID}" ovs-vsctl list mirror

step "2. Confirm sensor eth2 is UP in promiscuous mode with no IPv4 address"
run_on_sensor 'ip -br link show eth2; ip addr show eth2'

step "3. Confirm Zeek 9.0.2 is capturing live on eth2 (redef ignore_checksums = T)"
run_on_sensor 'systemctl is-active zeek-mirror.service && pgrep -af "/opt/zeek/bin/zeek"'

step "4. Inspect recent live Zeek http.log records (beacon vs benign APT vs normal portal)"
run_on_sensor '
  echo "--- Beacon check-ins (10.20.0.10 -> 198.51.100.10:8080, SyncAgent/0.1, 40B) ---"
  awk -F"\t" "\$3==\"10.20.0.10\" && \$5==\"198.51.100.10\" {print \$1, \$3, \"->\", \$5\":\"\$6, \$8, \$9\$10, \"UA=\"\$13, \"bytes=\"\$16, \"code=\"\$17}" /var/log/zeek-lab/live/http.log | tail -n 4
  echo ""
  echo "--- Benign periodic APT control (10.20.0.20 -> 198.51.100.30:80, Debian APT-HTTP, 960B) ---"
  awk -F"\t" "\$3==\"10.20.0.20\" && \$5==\"198.51.100.30\" {print \$1, \$3, \"->\", \$5\":\"\$6, \$8, \$9\$10, \"UA=\"\$13, \"bytes=\"\$16, \"code=\"\$17}" /var/log/zeek-lab/live/http.log | tail -n 4
  echo ""
  echo "--- Normal intranet portal browsing (* -> 198.51.100.20:80, Firefox, varied sizes) ---"
  awk -F"\t" "\$5==\"198.51.100.20\" {print \$1, \$3, \"->\", \$5\":\"\$6, \$8, \$9\$10, \"bytes=\"\$16, \"code=\"\$17}" /var/log/zeek-lab/live/http.log | tail -n 4
'

step "5. Inspect recent Zeek dns.log queries resolved by c2srv (198.51.100.20:53)"
run_on_sensor 'awk -F"\t" "\$10 ~ /(cdn-sync|updates|portal)\\./ {print \$1, \$3, \"Q=\"\$10, \"A=\"\$22}" /var/log/zeek-lab/live/dns.log | tail -n 6'

note "Step 02 complete. OVS SPAN mirror delivers branch workstation frames cleanly to Zeek on eth2."
