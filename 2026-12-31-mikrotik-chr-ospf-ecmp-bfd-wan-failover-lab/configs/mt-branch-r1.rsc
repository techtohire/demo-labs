# configs/mt-branch-r1.rsc — MikroTik RouterOS 7.25.1 Branch Dual-WAN OSPF + BFD
/system/identity/set name=MT-Branch-R1
/ip/address/add address=10.70.1.1/30 interface=ether1 comment="WAN-Primary"
/ip/address/add address=10.70.2.1/30 interface=ether2 comment="WAN-Backup"
/ip/address/add address=10.70.10.1/24 interface=ether3 comment="Branch-LAN"

# RouterOS 7 OSPF Instance, Backbone Area & Interface-Templates
/routing/ospf/instance/add name=ospf-wan version=2 router-id=10.70.255.1
/routing/ospf/area/add name=backbone area-id=0.0.0.0 instance=ospf-wan
/routing/ospf/interface-template/add area=backbone interfaces=ether1 type=ptp cost=10 comment="Primary-WAN"
/routing/ospf/interface-template/add area=backbone interfaces=ether2 type=ptp cost=20 comment="Backup-WAN"
/routing/ospf/interface-template/add area=backbone interfaces=ether3 passive comment="Branch-LAN"

# Native RouterOS 7 BFD (300ms x 3 -> ~900ms sub-second silent-drop detection!)
/routing/bfd/configuration/add interfaces=ether1,ether2 min-rx=300ms min-tx=300ms multiplier=3
/routing/ospf/interface-template/set [find interfaces=ether1] use-bfd=yes
/routing/ospf/interface-template/set [find interfaces=ether2] use-bfd=yes
