"""Owned GNS3 lab lifecycle and telnet consoles. No external network attachments."""
import json,pathlib,requests,telnetlib,time,re,subprocess
from concurrent.futures import ThreadPoolExecutor
ROOT=pathlib.Path(__file__).resolve().parent; OUT=ROOT/'run-output'; LAB=OUT; OUT.mkdir(exist_ok=True)
def api(path,method='GET',data=None):
 r=requests.request(method,'http://127.0.0.1:3080/v2'+path,json=data,timeout=120); r.raise_for_status(); return r.json() if r.content else None
class Console:
 def __init__(self,node): self.node=node; self.t=telnetlib.Telnet('127.0.0.1',node['console'],timeout=15)
 def read(self): return self.t.read_very_eager().decode(errors='replace')
 def cmd(self,cmd,delay=0.5):
  self.read(); self.t.write(cmd.encode()+b'\r'); result=''; deadline=time.time()+120
  while time.time()<deadline:
   time.sleep(.3); result+=re.sub(r'\x1b\[[0-9;?]*[A-Za-z]', '', self.read())
   if re.search(r'(?:^|[\r\n])[^\r\n]*[>#\$](?:[ \t]*(?:\r?\n|$))',result):break
  with (OUT/(self.node['name']+'-console.log')).open('a') as f:f.write(result)
  return result
 def ready(self,linux=False):
  result=''; deadline=time.time()+600; last_enter=0
  while time.time()<deadline:
   time.sleep(2); chunk=re.sub(r'\x1b\[[0-9;?]*[A-Za-z]', '', self.read()); result+=chunk
   if 'initial configuration dialog' in chunk:self.t.write(b'no\r')
   if 'Press RETURN' in chunk:self.t.write(b'\r')
   if linux and 'login:' in chunk:self.t.write(b'root\r')
   if linux and 'Password:' in chunk:raise RuntimeError('Unexpected password prompt in isolated host template')
   if (linux and re.search(r'(?:^|[\r\n])[^\r\n]*[#$]\s*$',result)) or (not linux and re.search(r'(?:^|[\r\n])(?:Router|EDGE|CUST)[>#]\s*$',result)):return result
   if time.time()-last_enter>30:
    self.t.write(b'\r');last_enter=time.time()
  raise TimeoutError(self.node['name']+' boot: '+result[-1000:])
class Lab:
 def __init__(self):self.p=None;self.nodes={};self.cons={}
 def build(self):
  ts=api('/templates'); (OUT/'templates.json').write_text(json.dumps(ts,indent=2)); (OUT/'projects-before.json').write_text(json.dumps(api('/projects'),indent=2))
  for name,cmd in [('docker-before',['docker','ps','-a','--no-trunc']),('networks-before',['docker','network','ls','--no-trunc'])]:
   result=subprocess.run(cmd,capture_output=True,text=True);(OUT/(name+'.txt')).write_text(result.stdout+result.stderr)
  self.p=api('/projects','POST',{'name':'live-demo-urpf-gns3-'+str(int(time.time()))[-6:]}); self.pid=self.p['project_id']
  for name,template,x,y in [('EDGE','Cisco IOSv 15.9.3-M12 (CML)',-180,0),('CUST','Cisco IOSv 15.9.3-M12 (CML)',180,0),('SERVER','CML Alpine 3.23.3 Host',-380,0),('CLIENT','CML Alpine 3.23.3 Host',380,0)]:
   t=next(t for t in ts if t['name']==template); self.nodes[name]=api(f'/projects/{self.pid}/templates/'+t['template_id'],'POST',{'name':name,'x':x,'y':y})
  for a,ap,b,bp in [('EDGE',0,'CUST',0),('EDGE',1,'CUST',1),('EDGE',2,'SERVER',0),('CUST',2,'CLIENT',0)]:
   api(f'/projects/{self.pid}/links','POST',{'nodes':[{'node_id':self.nodes[a]['node_id'],'adapter_number':ap,'port_number':0},{'node_id':self.nodes[b]['node_id'],'adapter_number':bp,'port_number':0}]})
  (OUT/'active-lab.json').write_text(json.dumps({'project':self.p,'nodes':self.nodes},indent=2))
  api(f'/projects/{self.pid}/nodes/start','POST')
  for name,node in self.nodes.items():self.cons[name]=Console(node)
  def boot(item):
   name,c=item;print('BOOT',name,flush=True);boot=c.ready(name in ['CLIENT','SERVER']);(OUT/(name+'-boot.log')).write_text(boot)
  with ThreadPoolExecutor(max_workers=4) as pool:list(pool.map(boot,self.cons.items()))
 def cleanup(self):
  log=[]
  for c in self.cons.values(): c.t.close()
  if self.p:
   for suffix,method in [('/nodes/stop','POST'),('/close','POST'),('','DELETE')]:
    try:api('/projects/'+self.pid+suffix,method);log.append(method+' '+self.pid+suffix+' OK')
    except Exception as e:log.append(str(e))
  now=api('/projects'); log.append('Owned project absent: '+str(not self.p or self.pid not in [x['project_id'] for x in now]))
  for file,cmd in [('docker-after',['docker','ps','-a','--no-trunc']),('networks-after',['docker','network','ls','--no-trunc'])]:
   r=subprocess.run(cmd,capture_output=True,text=True);(OUT/(file+'.txt')).write_text(r.stdout+r.stderr)
  log.append('Only QEMU nodes used. No Docker containers/networks created. No physical displays opened.')
  for path in [ROOT/'cleanup.txt',OUT/'cleanup.txt']:path.write_text('\n'.join(log)+'\n')
