import socket,select,time
class Telnet:
 def __init__(self,host,port,timeout=20):self.s=socket.create_connection((host,port),timeout);self.pending=b''
 def __enter__(self):return self
 def __exit__(self,*args):self.s.close()
 def write(self,data):self.s.sendall(data.replace(b'\xff',b'\xff\xff'))
 def read_very_eager(self):
  raw=self.pending; self.pending=b''
  while select.select([self.s],[],[],0)[0]:
   b=self.s.recv(65536)
   if not b:break
   raw+=b
  out=bytearray();i=0
  while i<len(raw):
   if raw[i]!=255:out.append(raw[i]);i+=1;continue
   if i+1>=len(raw):break
   c=raw[i+1]
   if c==255:out.append(255);i+=2
   elif c in (251,252,253,254):
    if i+2>=len(raw):break
    if c in (251,253):self.s.sendall(bytes([255,254 if c==251 else 252,raw[i+2]]))
    i+=3
   elif c==250:
    end=raw.find(b'\xff\xf0',i+2)
    if end<0:break
    i=end+2
   else:i+=2
  self.pending=raw[i:];return bytes(out)
