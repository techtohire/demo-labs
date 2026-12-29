import struct,socket,sys
from pathlib import Path
def decode(path):
 with open(path,'rb') as f:
  f.read(24)
  while len(h:=f.read(16))==16:
   sec,usec,n,orig=struct.unpack('<4I',h)
   b=f.read(n)
   if len(b)<n:break
   mac=b[6:12].hex(':')
   stamp=sec+usec/1e6
   if b[12:14]==b'\x08\x06':
    yield stamp,mac,'ARP',int.from_bytes(b[20:22],'big'),socket.inet_ntoa(b[28:32]),socket.inet_ntoa(b[38:42])
   if b[12:14]!=b'\x08\x00' or b[23]!=17:continue
   offset=14+4*(b[14]&15)
   if int.from_bytes(b[offset:offset+2],'big') not in [67,68]:continue
   d=b[offset+8:]
   opt=d[240:]
   while opt and opt[0]!=255:
    if opt[0]==53:
     yield stamp,mac,('other','discover','offer','request','decline','ack','nak','release','inform')[opt[2]],d[4:8].hex(),socket.inet_ntoa(d[16:20])
     break
    opt=opt[1:] if opt[0]==0 else opt[opt[1]+2:]
if __name__=='__main__':
 for f in sorted(Path('.').glob('*.pcap')):
  print(f)
  for row in list(decode(f))[-10:]:print(*row)
