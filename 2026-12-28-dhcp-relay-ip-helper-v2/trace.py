"""Read Ethernet DHCP transactions from an untagged, classic pcap."""
import struct,socket,sys
from pathlib import Path
ip=socket.inet_ntoa
def packets(file):
 f=Path(file).open('rb')
 magic=f.read(24)
 endian='<' if magic[0] in (212,77) else '>'
 while len(h:=f.read(16))==16:
  ts,us,size,_=struct.unpack(endian+'4I',h)
  raw=f.read(size)
  if len(raw)!=size or raw[12:14]!=b'\x08\x00' or raw[23]!=17:continue
  u=14+4*(raw[14]&15)
  src,dst=struct.unpack('!HH',raw[u:u+4])
  d=raw[u+8:]
  if d[236:240]!=bytes.fromhex('63825363'):continue
  o={};j=240
  while j<len(d) and d[j]!=255:
   if not d[j]:j+=1;continue
   length=d[j+1];o[d[j]]=d[j+2:j+2+length];j+=2+length
  yield (ts+us/1e6,d[4:8].hex(),['','Discover','Offer','Request','Decline','ACK','NAK','Release','Inform'][o[53][0]],f'{ip(raw[26:30])}:{src}',f'{ip(raw[30:34])}:{dst}',d,o)
if __name__=='__main__':
 rows=list(packets(sys.argv[1]))
 for ts,x,m,a,b,d,o in rows[-int(sys.argv[2]):]:
  print(f'{x}  {m:9} {a:19} -> {b:19} hops {d[3]}')
  print('  giaddr',ip(d[24:28]),' yiaddr',ip(d[16:20]),' client',d[28:34].hex(':'))
  if 54 in o: print('  server ID',ip(o[54]),' requested',ip(o[50]) if 50 in o else '-')
