import socket,time,sys
s=socket.socket(socket.AF_UNIX)
s.connect('/tmp/console')
s.settimeout(60)
def expect(marker,reply):
 data=b''
 while marker not in data:
  chunk=s.recv(4096)
  if not chunk:raise EOFError()
  data+=chunk
 s.sendall(reply+b'\r')
password=sys.stdin.buffer.readline().strip()
assert len(password)>=16
s.sendall(b'\r')
expect(b'Login:',b'admin+ct')
expect(b'Password:',b'')
expect(b'[Y/n]',b'n')
expect(b'new password>',password)
expect(b'repeat new password>',password)
expect(b'] >',b'/system identity print')
expect(b'name: MikroTik',b'/quit')
print('Router console confirmed the name MikroTik')
