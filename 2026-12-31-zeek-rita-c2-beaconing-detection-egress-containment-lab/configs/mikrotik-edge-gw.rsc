# configs/mikrotik-edge-gw.rsc - MikroTik CHR 7.25.1 Edge Gateway
/system identity set name=MikroTik-Edge-GW
/ip address add address=10.160.10.1/24 interface=ether1 comment=LAN-GW
/ip address add address=198.51.100.1/24 interface=ether2 comment=WAN-EXT
/ip firewall filter add chain=forward connection-state=established,related action=accept comment=Allow-Established
/ip firewall filter add chain=forward src-address=10.160.10.0/24 dst-address=198.51.100.0/24 action=accept comment=Allow-LAN-Egress
# Surgical C2 containment rule inserted at place-before=0 during incident response:
# /ip firewall filter add chain=forward place-before=0 src-address=10.160.10.10 dst-address=198.51.100.66 protocol=tcp dst-port=8443 action=drop log=yes log-prefix=C2-BLOCK comment=C2-Beacon-Block
