#!/usr/bin/env bash
# Replicate the 2027-01-01-ncclient-netconf-iosxe-lab GNS3 environment.
set -euo pipefail

echo "1. Build and start the GNS3 topology (Catalyst 8000V 17.18.02 + Auto-Host + Mgmt-Switch + NAT):"
echo "   python3 scripts/build_gns3_lab.py"
echo
echo "2. Baseline Cisco IOS XE router commands (pre-NETCONF):"
cat <<'EOF'
   configure terminal
   hostname IOSXE-RTR01
   no ip domain lookup
   ip domain name netconflab.local
   username netops privilege 15 secret NetconfLab2027!
   aaa new-model
   aaa authentication login default local
   aaa authorization exec default local
   interface GigabitEthernet1
    description OOB-MGMT-TO-AUTOHOST
    ip address 10.190.0.11 255.255.255.0
    no shutdown
   interface GigabitEthernet2
    description PRE-NETCONF-UPLINK
    ip address 10.190.20.1 255.255.255.0
    no shutdown
   crypto key generate rsa modulus 3072
   ip ssh version 2
   line vty 0 4
    transport input ssh
   end
   write memory
EOF
echo
echo "3. Enable NETCONF and the candidate datastore on IOSXE-RTR01:"
cat <<'EOF'
   configure terminal
   netconf-yang
   netconf-yang feature candidate-datastore
   end
   write memory
   show netconf-yang status
   show platform software yang-management process state
EOF
echo
echo "4. Configure Auto-Host (Debian 12 / Python 3.11 + ncclient 0.8.0):"
cat <<'EOF'
   ip addr add 10.190.0.10/24 dev eth0
   ip link set eth0 up
   pip3 install ncclient lxml
   ping -c 3 10.190.0.11
EOF
