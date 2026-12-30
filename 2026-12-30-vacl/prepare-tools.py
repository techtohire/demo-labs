import urllib.request,tarfile,io,pathlib,re
base='https://dl-cdn.alpinelinux.org/alpine/v3.23/main/x86_64/'
out=pathlib.Path('guest-tools');out.mkdir(exist_ok=True)
b=urllib.request.urlopen(base+'APKINDEX.tar.gz').read()
with tarfile.open(fileobj=io.BytesIO(b),mode='r:gz') as t:raw=t.extractfile('APKINDEX').read().decode()
pkgs={};providers={}
for block in raw.split('\n\n'):
 d=dict(l.split(':',1) for l in block.splitlines() if ':' in l)
 if 'P' not in d:continue
 pkgs[d['P']]=d
 for x in d.get('p','').split():providers[x.split('=')[0]]=d['P']
done=set()
def fetch(name):
 name=re.split('[=<>~]',name)[0];name=providers.get(name,name)
 if name in done:return
 if name not in pkgs:print('missing',name);return
 done.add(name);d=pkgs[name]
 for dep in d.get('D','').split():
  if not dep.startswith('!'):fetch(dep)
 fn=d['P']+'-'+d['V']+'.apk';(out/fn).write_bytes(urllib.request.urlopen(base+fn).read());print(fn)
for name in ['curl','busybox-extras']:fetch(name)

# Extract only runtime files into a private tools tree, never system paths.
import subprocess
root=pathlib.Path('tools-root');root.mkdir(exist_ok=True)
for f in out.glob('*.apk'):
 if f.name.startswith(('musl-','busybox-1')):continue
 with tarfile.open(f,mode='r:gz',ignore_zeros=True) as t:
  members=[m for m in t.getmembers() if m.name.startswith(('usr/bin/','usr/lib/','lib/')) and (m.isfile() or m.isdir() or m.issym())]
  t.extractall(root,members=members,filter='data')
subprocess.run(['genisoimage','-quiet','-J','-R','-o','vacl-tools.iso',str(root)],check=True)
print('Attach vacl-tools.iso as a CD-ROM to each Alpine node while stopped, then start it.')
