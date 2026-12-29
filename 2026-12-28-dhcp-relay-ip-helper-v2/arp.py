"""List proxy responses to probes of this lab's lease range."""
import struct,socket
f=open('server.pcap','rb')
order='<' if f.read(24)[0] in (212,77) else '>'
answers={}
while len(h:=f.read(16))==16:
 b=f.read(struct.unpack_from(order+'I',h,8)[0])
 if b[12:14]!=b'\x08\x06' or b[20:22]!=b'\0\2':continue
 if b[28:31]==bytes([10,10,0]) and 100<=b[31]<=110:
  answers[b[31]]=b[22:28].hex(':')
for last,mac in sorted(answers.items()):print(f'10.10.0.{last}   {mac}')
