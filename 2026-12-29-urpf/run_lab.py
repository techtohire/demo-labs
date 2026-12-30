from lab_driver import *
lab=Lab()
results=[]
def run(node,cmd,delay=.5):
 out=lab.cons[node].cmd(cmd,delay); results.append({'node':node,'command':cmd,'output':out}); print(node,cmd,'\n',out,flush=True); (OUT/'verification.json').write_text(json.dumps(results,indent=2)); return out
def conf(node,commands):
 run(node,'configure terminal')
 for cmd in commands:run(node,cmd)
 run(node,'end')
try:
 lab.build()
 for name,ips,route in [('EDGE',['10.0.0.1','10.0.1.1','198.51.100.1'],'ip route 192.0.2.0 255.255.255.0 10.0.0.2'),('CUST',['10.0.0.2','10.0.1.2','192.0.2.1'],'ip route 198.51.100.0 255.255.255.0 10.0.0.1')]:
  run(name,'enable'); run(name,'terminal length 0'); cmds=['hostname '+name,'no ip domain-lookup','no logging console','line console 0','exec-timeout 0 0','exit','ip cef']
  for i,ip in enumerate(ips):cmds += [f'interface GigabitEthernet0/{i}',f'ip address {ip} '+('255.255.255.252' if i<2 else '255.255.255.0'),'no shutdown','exit']
  cmds += [route]; conf(name,cmds)
 for name,ip,gw in [('CLIENT','192.0.2.10','192.0.2.1'),('SERVER','198.51.100.10','198.51.100.1')]:
  run(name,'ip addr add '+ip+'/24 dev eth0');run(name,'ip link set eth0 up');run(name,'ip route replace default via '+gw)
 time.sleep(8)
 run('CLIENT','ping -c 4 -W 1 198.51.100.10',6)
 conf('EDGE',['interface GigabitEthernet0/0','ip verify unicast source reachable-via rx'])
 run('EDGE','show cef interface GigabitEthernet0/0');run('EDGE','show ip interface GigabitEthernet0/0');run('CLIENT','ping -c 4 -W 1 198.51.100.10',6)
 run('CLIENT','ip addr add 203.0.113.10/32 dev eth0');run('CLIENT','ping -I 203.0.113.10 -c 4 -W 1 198.51.100.10',6)
 run('EDGE','show ip interface GigabitEthernet0/0');run('EDGE','show ip traffic')
 conf('EDGE',['ip route 192.0.2.0 255.255.255.0 10.0.1.2','no ip route 192.0.2.0 255.255.255.0 10.0.0.2'])
 run('EDGE','show ip cef 192.0.2.10');run('CLIENT','ping -c 4 -W 1 198.51.100.10',6);run('EDGE','show ip interface GigabitEthernet0/0')
 conf('EDGE',['interface GigabitEthernet0/0','ip verify unicast source reachable-via any'])
 run('CLIENT','ping -c 4 -W 1 198.51.100.10',6);run('CLIENT','ping -I 203.0.113.10 -c 4 -W 1 198.51.100.10',6)
 conf('CUST',['ip route 203.0.113.10 255.255.255.255 192.0.2.10'])
 conf('EDGE',['ip route 0.0.0.0 0.0.0.0 10.0.0.2'])
 run('CLIENT','ping -I 203.0.113.10 -c 4 -W 1 198.51.100.10',6)
 conf('EDGE',['interface GigabitEthernet0/0','ip verify unicast source reachable-via any allow-default'])
 run('CLIENT','ping -I 203.0.113.10 -c 4 -W 1 198.51.100.10',6);run('EDGE','show ip interface GigabitEthernet0/0')
 conf('EDGE',['access-list 10 permit host 203.0.113.10','interface GigabitEthernet0/0','ip verify unicast source reachable-via any 10'])
 run('CLIENT','ping -I 203.0.113.10 -c 4 -W 1 198.51.100.10',6);run('EDGE','show ip interface GigabitEthernet0/0');run('EDGE','show access-lists 10')
 conf('EDGE',['ip route 192.0.2.0 255.255.255.0 10.0.0.2','no ip route 192.0.2.0 255.255.255.0 10.0.1.2','no ip route 0.0.0.0 0.0.0.0 10.0.0.2','interface GigabitEthernet0/0','ip verify unicast source reachable-via rx','exit','no access-list 10'])
 run('CLIENT','ping -c 4 -W 1 198.51.100.10',6)
 for name in ['EDGE','CUST']:(LAB/(name+'-verified.cfg')).write_text(run(name,'show running-config',2))
 (OUT/'VERIFICATION_COMPLETE.txt').write_text('Review verification.json before authoring narration.\n')
finally:lab.cleanup()
