#!/usr/bin/env python3
"""Stage an already downloaded Alpine iperf3 APK over an end-host console.
Use only on this lab's Alpine endpoint, logged in as root. No GNS3 internet link.
"""
import argparse,base64,pathlib,time,socket,re
p=argparse.ArgumentParser();p.add_argument('console_port',type=int);p.add_argument('apk',type=pathlib.Path);args=p.parse_args()
assert args.apk.name.endswith('.apk')
s=socket.create_connection(('127.0.0.1',args.console_port),10);s.settimeout(.2)
def read(seconds):
 end=time.monotonic()+seconds;data=b''
 while time.monotonic()<end:
  try:data+=s.recv(65536)
  except socket.timeout:pass
 return data.decode('utf-8','replace')
def command(line,delay=1):s.sendall(line.encode()+b'\r');return read(delay)
print(command('stty -echo'))
try:
 command("cat > /tmp/iperf.apk.b64 <<'ENDPKG'")
 data=base64.b64encode(args.apk.read_bytes()).decode()
 for i in range(0,len(data),512):
  s.sendall(data[i:i+512].encode()+b'\r');time.sleep(.03)
 print(command('ENDPKG',2))
 print(command('base64 -d /tmp/iperf.apk.b64 > /tmp/iperf.apk',2))
 print(command('apk add --no-network /tmp/iperf.apk',10))
 print(command('iperf3 --version',2))
finally:
 print(command('stty echo'));s.close()
