# configs/mt-hq-r2.rsc — MikroTik RouterOS 7.25.1 HQ Dual-WAN OSPF + BFD
/system/identity/set name=MT-HQ-R2
/ip/address/add address=10.70.1.2/30 interface=ether1 comment="WAN-Primary"
/ip/address/add address=10.70.2.2/30 interface=ether2 comment="WAN-Backup"
/ip/address/add address=10.70.20.1/24 interface=ether3 comment="HQ-LAN"

# RouterOS 7 OSPF Instance, Backbone Area & Interface-Templates
/routing/ospf/instance/add name=ospf-wan version=2 router-id=10.70.255.2
/routing/ospf/area/add name=backbone area-id=0.0.0.0 instance=ospf-wan
/routing/ospf/interface-template/add area=backbone interfaces=ether1 type=ptp cost=10 comment="Primary-WAN"
/routing/ospf/interface-template/add area=backbone interfaces=ether2 type=ptp cost=20 comment="Backup-WAN"
/routing/ospf/interface-template/add area=backbone interfaces=ether3 passive comment="HQ-LAN"

# Native RouterOS 7 BFD (300ms x 3)
/routing/bfd/configuration/add interfaces=ether1,ether2 min-rx=300ms min-tx=300ms multiplier=3
/routing/ospf/interface-template/set [find interfaces=ether1] use-bfd=yes
/routing/ospf/interface-template/set [find interfaces=ether2] use-bfd=yes
