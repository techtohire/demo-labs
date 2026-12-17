#!/usr/bin/env bash
# Removes all lab additions from vyos-r1, frr-core, and vyos-r2,
# restoring the original robot-scrapli-qwen-assurance baseline.
# Run from the Ubuntu VM (demo@demo-lab); hops via ci.
set -euo pipefail

CI_IP="${CI_IP:-$(cat ~/rf-lab/ci_ip.txt)}"
SSH_KEY="${SSH_KEY:-$HOME/.ssh/id_ed25519}"
SSH_OPTS=(-n -i "$SSH_KEY" -o StrictHostKeyChecking=no -o BatchMode=yes)

echo "[1/3] Removing RTBH peering & policy from frr-core (10.12.0.2)"
ssh "${SSH_OPTS[@]}" "netops@${CI_IP}" '
ssh -n -i ~/.ssh/id_ed25519 -o StrictHostKeyChecking=no -o BatchMode=yes netops@10.12.0.2 "
sudo vtysh \
  -c \"configure terminal\" \
  -c \"router bgp 65001\" \
  -c \"address-family ipv4 unicast\" \
  -c \"no neighbor 10.23.0.2 route-map TO-VYOS-R2-OUT out\" \
  -c \"exit-address-family\" \
  -c \"no neighbor 10.20.0.50\" \
  -c \"exit\" \
  -c \"no route-map RTBH-IN\" \
  -c \"no route-map RTBH-OUT\" \
  -c \"no route-map TO-VYOS-R2-OUT\" \
  -c \"no bgp community-list standard RTBH-BLACKHOLE\" \
  -c \"no ip prefix-list RTBH-VICTIM-32\" \
  -c \"no ip route 192.0.2.1/32 blackhole\" \
  -c \"end\" \
  -c \"write memory\"
"
'

echo "[2/3] Removing sFlow export from vyos-r1 (10.20.0.1)"
ssh "${SSH_OPTS[@]}" "netops@${CI_IP}" '
ssh -n -i ~/.ssh/id_ed25519 -o StrictHostKeyChecking=no -o BatchMode=yes vyos@10.20.0.1 "
source /opt/vyatta/etc/functions/script-template
configure
delete system sflow
commit
save
exit
"
'

echo "[3/3] Removing victim IP 198.51.100.100/24 from vyos-r2 (10.23.0.2)"
ssh "${SSH_OPTS[@]}" "netops@${CI_IP}" '
ssh -n -i ~/.ssh/id_ed25519 -o StrictHostKeyChecking=no -o BatchMode=yes vyos@10.23.0.2 "
source /opt/vyatta/etc/functions/script-template
configure
delete interfaces ethernet eth1 address 198.51.100.100/24
commit
save
exit
"
'

echo "Router cleanup complete. Original rf-lab baseline restored."
