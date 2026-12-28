"""Small Windows helpers for the disposable router."""
import subprocess as sp,os,sys
from pathlib import Path
docker=['wsl.exe','-d','Ubuntu-24.04','--exec','docker']
compose=docker+['compose','-p','mikrotik-mcp-demo']
box=docker+['exec','-i','mikrotik-mcp-demo-router']
def ports():
 win=sp.check_output(['powershell','-NoProfile','-Command','Get-NetTCPConnection -State Listen -ErrorAction Stop | Select-Object -ExpandProperty LocalPort']).decode()
 for listing in [win,sp.check_output(docker[:-1]+['ss','-ltn']).decode(),sp.check_output(docker+['ps','--format','{{.Ports}}']).decode()]:
  if any(str(v) in listing for v in [13622,13680]):raise SystemExit('A lab port is busy')
 print('Local ports 13622 and 13680 are free.',flush=True)
def main(a):
 cmd=a[0]
 if cmd=='up':
  ports()
  sp.run(compose+['up','-d','--quiet-pull'],check=True,stdout=sp.PIPE,stderr=sp.PIPE)
  sp.run(compose+['ps','--format','{{.Name}}  {{.State}}'],check=True)
 elif cmd=='down':sp.run(compose+['down','-v'],check=True)
 elif cmd=='console':
  sp.run(box+['python','/lesson/console.py'],input=(os.environ['LAB_PASSWORD']+'\n').encode(),check=True,timeout=140)
 elif cmd in ['staff','guest']:
  pid=sp.check_output(box+['cat','/tmp/'+cmd]).decode().strip()
  r=sp.run(box+['nsenter','-t',pid,'-n',*a[1:]])
  if r.returncode not in (0,1):raise SystemExit(r.returncode)
 elif cmd=='client':sp.run(box+['sh','/lesson/client.sh',*a[1:]],check=True)
 elif cmd=='install':
  sp.run(box+['sh','-ec','apk add --no-cache qemu-system-x86_64 iproute2 iputils util-linux >install.log 2>&1; tail -1 install.log'],check=True)
 elif cmd=='fetch':
  sp.run(box+['wget','-q','-O','router.zip','https://download.mikrotik.com/routeros/7.20.6/chr-7.20.6.img.zip'],check=True)
  sp.run(box+['ls','-lh','router.zip'],check=True)
 elif cmd=='extract':sp.run(box+['unzip','router.zip'],check=True)
 elif cmd=='boot':sp.run(box+['sh','/lesson/boot.sh'],check=True)
 elif cmd=='model':
  import urllib.request,json
  url=os.environ['OLLAMA_BASE_URL'].split(',')[0]+'/api/tags'
  for item in json.load(urllib.request.urlopen(url,timeout=900))['models']:
   if item['name']=='qwen4-uncensored:latest':print(item['name'],'available')
if __name__=='__main__':main(sys.argv[1:])
