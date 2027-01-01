# configs/mikrotik-edge-gw.rsc — MikroTik CHR 7.25.1 Enterprise Gateway
/system identity set name=MikroTik-Edge-GW
/ip address add address=10.199.10.1/24 interface=ether1 comment="Client-LAN"
/ip address add address=10.199.20.1/24 interface=ether2 comment="DNS-DMZ"
/ip address add address=198.51.100.1/24 interface=ether3 comment="External-DNS"

# Allow Client LAN to query ONLY our internal BIND9 Validating Resolver (10.199.20.10)
/ip firewall filter add chain=forward src-address=10.199.10.0/24 dst-address=10.199.20.10 protocol=udp dst-port=53 action=accept comment="ALLOW-INTERNAL-DNS-UDP"
/ip firewall filter add chain=forward src-address=10.199.10.0/24 dst-address=10.199.20.10 protocol=tcp dst-port=53 action=accept comment="ALLOW-INTERNAL-DNS-TCP"

# Drop rogue direct external DNS bypass attempts from Client LAN (logged + counted!)
/ip firewall filter add chain=forward src-address=10.199.10.0/24 dst-address=198.51.100.0/24 protocol=udp dst-port=53 action=drop log=yes log-prefix="DNS-BYPASS-DROP " comment="BLOCK-DIRECT-DNS-BYPASS-UDP"
/ip firewall filter add chain=forward src-address=10.199.10.0/24 dst-address=198.51.100.0/24 protocol=tcp dst-port=53 action=drop log=yes log-prefix="DNS-BYPASS-DROP " comment="BLOCK-DIRECT-DNS-BYPASS-TCP"
