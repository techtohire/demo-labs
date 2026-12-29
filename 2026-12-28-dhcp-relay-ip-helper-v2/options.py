from trace import *
o=[r for r in packets('server.pcap') if r[2]=='ACK'][-1][-1]
for key,name in [(1,'Subnet mask'),(3,'Router'),(51,'Lease seconds'),(54,'Server ID')]:
 print(f'{key:2}  {name:16}',int.from_bytes(o[key],'big') if key==51 else ip(o[key]))
