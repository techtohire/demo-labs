#!/usr/bin/env python3
"""Build and verify the recorded real-EOS GNS3 lab, with owned-resource cleanup."""
import argparse,json,pathlib,time,uuid,urllib.request,subprocess,re
from telnet_console import Telnet
ROOT=pathlib.Path(__file__).resolve().parent

def main():
 parser=argparse.ArgumentParser(description=__doc__)
 parser.add_argument('--server',default='http://127.0.0.1:3080')
 parser.add_argument('--console-host',default='127.0.0.1')
 parser.add_argument('--interactive',action='store_true',help='Hold after verification until Enter; Ctrl-C also cleans up.')
 args=parser.parse_args();project=None;containers=[];log=[]
 def api(method,path,data=None):
  request=urllib.request.Request(args.server+'/v2'+path,method=method,data=json.dumps(data).encode() if data is not None else None,headers={'Content-Type':'application/json'})
  with urllib.request.urlopen(request,timeout=180) as response:
   raw=response.read();return json.loads(raw) if raw else None
 def record(message):
  print(message,flush=True);log.append(message)
 def console(port,command,delay=1):
  with Telnet(args.console_host,port) as t:
   time.sleep(.15);t.read_very_eager();t.write(command.encode()+b'\r');time.sleep(delay);out=t.read_very_eager().decode(errors='replace')
  record(out);return out
 def docker(args_):
  try:return subprocess.run(['docker',*args_],capture_output=True,text=True,timeout=30)
  except (FileNotFoundError,subprocess.TimeoutExpired):return None
 templates=api('GET','/templates');baseline_projects=api('GET','/projects')
 (ROOT/'templates-observed.json').write_text(json.dumps(templates,indent=2))
 (ROOT/'projects-before.json').write_text(json.dumps(baseline_projects,indent=2))
 for file,cmd in [('docker-before.txt',['ps','-a','--no-trunc']),('networks-before.txt',['network','ls','--no-trunc'])]:
  r=docker(cmd);(ROOT/file).write_text(r.stdout+r.stderr if r else 'Docker CLI unavailable; GNS3 remains cleanup owner.\n')
 byname={t['name']:t['template_id'] for t in templates}
 required=['Arista cEOS-lab - LabForge','VPCS','CML Alpine 3.23.3 Host']
 missing=[n for n in required if n not in byname]
 if missing:raise SystemExit('Missing installed templates: '+', '.join(missing))
 try:
  project=api('POST','/projects',{'name':'live-demo-private-vlans-'+uuid.uuid4().hex[:6]});pid=project['project_id']
  record('Created own project '+project['name']+' '+pid)
  nodes={}
  for i,(name,template) in enumerate([('SW',required[0]),('ISO-A','VPCS'),('ISO-B','VPCS'),('COMM-A','VPCS'),('COMM-B','VPCS'),('PROM-SERVER',required[2])]):
   node=api('POST',f'/projects/{pid}/templates/{byname[template]}',{'compute_id':'local','name':name,'x':(i-3)*170,'y':0 if i==0 else 180});nodes[name]=node
   cid=node.get('properties',{}).get('container_id')
   if cid:containers.append(cid)
   if i:api('POST',f'/projects/{pid}/links',{'nodes':[{'node_id':nodes['SW']['node_id'],'adapter_number':i,'port_number':0},{'node_id':node['node_id'],'adapter_number':0,'port_number':0}]})
  api('POST',f'/projects/{pid}/nodes/start')
  record('Nodes started. Waiting for vendor EOS initialization. No external network is attached.')
  time.sleep(75)
  sw=nodes['SW']['properties']['aux']
  console(sw,'Cli',3);console(sw,'enable');console(sw,'terminal length 0');console(sw,'terminal width 132')
  version=console(sw,'show version',2)
  if 'Arista cEOSLab' not in version:raise RuntimeError('Native EOS CLI did not become ready: '+version)
  console(sw,'configure terminal')
  in_submode=False
  for command in (ROOT/'switch.cfg').read_text().splitlines():
   if not command.strip() or command.strip()=='!':continue
   if not command.startswith(' '):
    if in_submode:console(sw,'exit',.2)
    in_submode=command.startswith(('vlan ','interface '))
   result=console(sw,command.strip(),.5)
   if '% Invalid' in result or '% Unrecognized' in result:raise RuntimeError(result)
  console(sw,'end');console(sw,'show vlan private-vlan')
  for i,name in enumerate(['ISO-A','ISO-B','COMM-A','COMM-B'],11):console(nodes[name]['console'],f'ip 10.100.0.{i}/24 10.100.0.1',4)
  srv=nodes['PROM-SERVER']['console'];out=console(srv,'',1)
  if 'login:' in out:console(srv,'root')
  for command in ['hostname PROM-SERVER','ip link set eth0 up','ip address add 10.100.0.1/24 dev eth0']:
   console(srv,command)
  tests=[('ISO-A','10.100.0.12',False),('ISO-B','10.100.0.11',False),('COMM-A','10.100.0.14',True),('COMM-B','10.100.0.13',True),('COMM-A','10.100.0.11',False),('ISO-A','10.100.0.13',False)]+[(n,'10.100.0.1',True) for n in ['ISO-A','ISO-B','COMM-A','COMM-B']]
  failures=[]
  for name,destination,expected in tests:
   result=console(nodes[name]['console'],f'ping {destination} -c 3',8)
   replies=len(re.findall(r'bytes from '+re.escape(destination),result))
   passed=replies==3 if expected else (replies==0 and ('not reachable' in result or 'timeout' in result))
   record(f'{name} -> {destination}: expected {"ALLOW" if expected else "DENY"}, replies={replies}, {"PASS" if passed else "FAIL"}')
   if not passed:failures.append((name,destination))
  if failures:raise RuntimeError('Traffic matrix failed: '+str(failures))
  record('Required traffic matrix passed on the real EOS node.')
  if args.interactive:input('Lab ready. Use the GNS3 telnet consoles. Press Enter to stop/delete this lab: ')
 finally:
  cleanup=[]
  if project:
   # This installed cEOS image can stall a GNS3 stop request. Bound its own shutdown first.
   for cid in containers:
    r=docker(['stop','--timeout','10',cid])
    cleanup.append('Stopped owned container '+cid+' rc='+str(r.returncode if r else 'unavailable'))
   for method,path in [('POST',f'/projects/{project["project_id"]}/nodes/stop'),('POST',f'/projects/{project["project_id"]}/close'),('DELETE',f'/projects/{project["project_id"]}')]:
    try:api(method,path);cleanup.append(method+' '+path+' OK')
    except Exception as error:cleanup.append(method+' '+path+' FAILED '+str(error))
   for cid in containers:
    r=docker(['inspect',cid])
    if r and r.returncode==0:
     r=docker(['rm','-f',cid]);cleanup.append('Removed residual owned container '+cid+' rc='+str(r.returncode if r else 'unavailable'))
  for filename,cmd in [('docker-after.txt',['ps','-a','--no-trunc']),('networks-after.txt',['network','ls','--no-trunc'])]:
   r=docker(cmd)
   if r:
    (ROOT/filename).write_text(r.stdout+r.stderr)
    before=(ROOT/filename.replace('after','before')).read_text()
    before_ids={line.split()[0] for line in before.splitlines()[1:]}
    after_ids={line.split()[0] for line in r.stdout.splitlines()[1:]}
    cleanup.append(filename+' IDs match baseline: '+str(before_ids==after_ids))
  try:
   remaining=api('GET','/projects')
   cleanup.append('Own project absent: '+str(not project or project['project_id'] not in {p['project_id'] for p in remaining}))
  except Exception as error:cleanup.append('Project verification failed: '+str(error))
  (ROOT/'run-transcript.txt').write_text('\n'.join(log)+'\n')
  (ROOT/'cleanup.txt').write_text('\n'.join(cleanup)+'\n')
  print('\n'.join(cleanup))
if __name__=='__main__':main()
