#!/usr/bin/env bash
# Idempotently configures vyos-r2 (victim IP), vyos-r1 (sFlow v5 export),
# and frr-core (GoBGP RTBH eBGP peering + RFC 7999 blackhole policy).
# Run from the Ubuntu VM (demo@demo-lab); hops via ci.
set -euo pipefail

CI_IP="${CI_IP:-$(cat ~/rf-lab/ci_ip.txt)}"
SSH_KEY="${SSH_KEY:-$HOME/.ssh/id_ed25519}"
SSH_OPTS=(-n -i "$SSH_KEY" -o StrictHostKeyChecking=no -o BatchMode=yes)

echo "[1/3] Configuring vyos-r2 (10.23.0.2): victim IP 198.51.100.100/24 on eth1"
ssh "${SSH_OPTS[@]}" "netops@${CI_IP}" '
ssh -n -i ~/.ssh/id_ed25519 -o StrictHostKeyChecking=no -o BatchMode=yes vyos@10.23.0.2 "
source /opt/vyatta/etc/functions/script-template
configure
set interfaces ethernet eth1 address 198.51.100.100/24
commit
save
exit
"
'

echo "[2/3] Configuring vyos-r1 (10.20.0.1): sFlow v5 export to 10.20.0.50:6343"
ssh "${SSH_OPTS[@]}" "netops@${CI_IP}" '
ssh -n -i ~/.ssh/id_ed25519 -o StrictHostKeyChecking=no -o BatchMode=yes vyos@10.20.0.1 "
source /opt/vyatta/etc/functions/script-template
configure
set system sflow agent-address 10.20.0.1
set system sflow interface eth1
set system sflow polling 10
set system sflow sampling-rate 10
set system sflow server 10.20.0.50 port 6343
commit
save
exit
"
'

echo "[3/3] Configuring frr-core (10.12.0.2): GoBGP RTBH peering and blackhole policy"
ssh "${SSH_OPTS[@]}" "netops@${CI_IP}" '
ssh -n -i ~/.ssh/id_ed25519 -o StrictHostKeyChecking=no -o BatchMode=yes netops@10.12.0.2 "
sudo vtysh \
  -c \"configure terminal\" \
  -c \"ip route 192.0.2.1/32 blackhole\" \
  -c \"ip prefix-list RTBH-VICTIM-32 seq 10 permit 198.51.100.0/24 ge 32 le 32\" \
  -c \"bgp community-list standard RTBH-BLACKHOLE seq 5 permit blackhole\" \
  -c \"route-map RTBH-IN permit 10\" \
  -c \"match ip address prefix-list RTBH-VICTIM-32\" \
  -c \"match community RTBH-BLACKHOLE\" \
  -c \"set ip next-hop 192.0.2.1\" \
  -c \"set local-preference 200\" \
  -c \"exit\" \
  -c \"route-map RTBH-OUT deny 10\" \
  -c \"exit\" \
  -c \"route-map TO-VYOS-R2-OUT deny 10\" \
  -c \"match community RTBH-BLACKHOLE\" \
  -c \"exit\" \
  -c \"route-map TO-VYOS-R2-OUT permit 20\" \
  -c \"exit\" \
  -c \"router bgp 65001\" \
  -c \"neighbor 10.20.0.50 remote-as 65100\" \
  -c \"neighbor 10.20.0.50 description GoBGP RTBH controller on ci\" \
  -c \"neighbor 10.20.0.50 ebgp-multihop 5\" \
  -c \"neighbor 10.20.0.50 update-source 10.12.0.2\" \
  -c \"neighbor 10.20.0.50 timers 3 9\" \
  -c \"neighbor 10.20.0.50 timers connect 5\" \
  -c \"address-family ipv4 unicast\" \
  -c \"neighbor 10.20.0.50 route-map RTBH-IN in\" \
  -c \"neighbor 10.20.0.50 route-map RTBH-OUT out\" \
  -c \"neighbor 10.23.0.2 route-map TO-VYOS-R2-OUT out\" \
  -c \"exit-address-family\" \
  -c \"exit\" \
  -c \"end\" \
  -c \"write memory\"
"
'

echo "=== Verification ==="
ssh "${SSH_OPTS[@]}" "netops@${CI_IP}" '
echo "--- Ping victim (198.51.100.100) and canary (198.51.100.1) from ci ---"
ping -c 2 -W 1 198.51.100.100
ping -c 2 -W 1 198.51.100.1
echo "--- vyos-r1 hsflowd service ---"
ssh -n -i ~/.ssh/id_ed25519 -o StrictHostKeyChecking=no -o BatchMode=yes vyos@10.20.0.1 "systemctl is-active hsflowd"
echo "--- frr-core BGP summary ---"
ssh -n -i ~/.ssh/id_ed25519 -o StrictHostKeyChecking=no -o BatchMode=yes netops@10.12.0.2 "sudo vtysh -c \"show bgp ipv4 unicast summary\""
'
