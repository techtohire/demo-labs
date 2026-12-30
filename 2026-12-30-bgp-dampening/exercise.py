#!/usr/bin/env python3
"""Withdraw/readvertise one lab prefix over the real CUST telnet console."""
from runtime import *
import argparse,ipaddress
p=argparse.ArgumentParser();p.add_argument('--prefix',default='10.20.20.0/24',choices=['10.20.20.0/24','10.40.40.0/24']);p.add_argument('--count',type=int,default=4);a=p.parse_args()
if not 1<=a.count<=10:raise SystemExit('Use 1 to 10 flaps')
s=json.loads((WORK/'lab-state.json').read_text());c=Console(s['nodes']['CUST']);i=Console(s['nodes']['ISP']);net=ipaddress.ip_network(a.prefix);statement=f'network {net.network_address} mask {net.netmask}'
try:
 for n in range(a.count):
  c.config(['configure terminal','router bgp 65002','no '+statement,'end']);time.sleep(2)
  c.config(['configure terminal','router bgp 65002',statement,'end']);time.sleep(2)
  print(i.cmd('show ip bgp '+str(net.network_address)))
 print(i.cmd('show ip bgp dampening flap-statistics'))
 print(i.cmd('show ip bgp dampening dampened-paths'))
finally:c.close();i.close()
