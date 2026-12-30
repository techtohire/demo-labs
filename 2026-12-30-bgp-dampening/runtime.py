import requests,json,pathlib,time,pexpect,signal,traceback,subprocess,sys
ROOT=pathlib.Path(__file__).resolve().parent;WORK=ROOT/'run-artifacts';OUT=WORK;LAB=ROOT;BASE='http://127.0.0.1:3080/v2'
WORK.mkdir(exist_ok=True)
def api(method,path,data=None):
 r=requests.request(method,BASE+path,json=data,timeout=120);r.raise_for_status();return r.json() if r.content else None
class Console:
 def __init__(self,node):
  self.node=node; self.c=pexpect.spawn('telnet',['127.0.0.1',str(node['console'])],encoding='utf-8',timeout=120);self.c.delaybeforesend=.15
  self.log=open(OUT/(node['name']+'-console.txt'),'a');self.c.logfile_read=self.log
 def boot(self,host=False):
  c=self.c;end=time.time()+600
  while time.time()<end:
   i=c.expect([r'\[yes/no\]:',r'Press RETURN',r'\n(?:Router|ISP|CUST)[>#]',r'login:',r'[#\$] ',pexpect.TIMEOUT],timeout=15)
   if i==0:c.send('no\r');time.sleep(3)
   elif i==1:c.send('\r')
   elif i==2:
    c.send('enable\r');time.sleep(2);self.drain();return
   elif i==3:c.send('root\r');time.sleep(2)
   elif i==4 and host:self.drain();return
   else:c.send('\r')
  raise RuntimeError('boot timeout '+self.node['name'])
 def drain(self):
  data=''
  while True:
   try:data+=self.c.read_nonblocking(65536,timeout=1)
   except pexpect.TIMEOUT:break
  return data
 def cmd(self,cmd,delay=.3):
  self.drain();self.c.send(cmd+'\r');time.sleep(delay)
  self.c.expect(r'(?:^|\n)(?:ISP|CUST|Router|ISP-HOST|CUST-HOST)(?:\([^\r\n]*\))?[>#] ?|(?:^|\n)(?:ISP-HOST|CUST-HOST|localhost):[^\r\n]*# ?',timeout=120);s=self.c.before+self.c.after
  self.log.flush()
  if '% Invalid input' in s or '% Incomplete' in s:raise RuntimeError(cmd+'\n'+s)
  return s
 def config(self,commands):
  for cmd in commands:self.cmd(cmd)
  print(self.node['name']+' configured',flush=True)
 def close(self):self.c.close();self.log.close()
def cleanup(pid):
 lines=['Cleanup for demo project '+str(pid)]
 if pid:
  for method,path in [('POST',f'/projects/{pid}/nodes/stop'),('POST',f'/projects/{pid}/close'),('DELETE',f'/projects/{pid}')]:
   try:api(method,path);lines.append(method+' '+path+' OK')
   except Exception as e:lines.append('ERROR '+str(e))
 after=api('GET','/projects');(WORK/'projects-after.json').write_text(json.dumps(after,indent=2))
 lines.append('Demo project absent: '+str(all(p['project_id']!=pid for p in after)))
 for cmd,file in [(['docker','ps','-a','--no-trunc'],'docker'),(['docker','network','ls','--no-trunc'],'networks')]:
  s=subprocess.check_output(cmd,text=True);(WORK/(file+'-after.txt')).write_text(s);lines.append(file+' unchanged: '+str(s==(WORK/(file+'-before.txt')).read_text()))
 for f in [ROOT/'cleanup.txt',OUT/'cleanup.txt']:f.write_text('\n'.join(lines)+'\n')
