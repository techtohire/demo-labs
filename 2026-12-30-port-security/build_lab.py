#!/usr/bin/env python3
"""Build only this lab; Ctrl-C/Enter cleans up in finally. Python stdlib only."""
import json,urllib.request,uuid,pathlib,subprocess
BASE='http://127.0.0.1:3080/v2'
HERE=pathlib.Path(__file__).resolve().parent

def api(path,data=None,method=None):
 req=urllib.request.Request(BASE+path,data=json.dumps(data).encode() if data is not None else None,headers={'Content-Type':'application/json'},method=method)
 with urllib.request.urlopen(req,timeout=180) as r:
  raw=r.read();return json.loads(raw) if raw else None

def main():
 templates=api('/templates');(HERE/'template-inventory.txt').write_text('\n'.join(x['name'] for x in templates)+'\n')
 byname={t['name']:t for t in templates}
 required={'SW1':'Cisco IOSvL2 2020 (CML)','R1':'Cisco IOSv 15.9.3-M12 (CML)','CLIENT':'CML Alpine 3.23.3 Host','SERVER':'CML Alpine 3.23.3 Host'}
 missing=set(required.values())-byname.keys()
 if missing:raise SystemExit('Missing existing templates: '+', '.join(sorted(missing)))
 (HERE/'projects-before.json').write_text(json.dumps(api('/projects'),indent=2))
 for filename,args in [('docker-before.txt',['docker','ps','-a','--no-trunc']),('networks-before.txt',['docker','network','ls','--no-trunc'])]:
  p=subprocess.run(args,capture_output=True,text=True);(HERE/filename).write_text(p.stdout+p.stderr)
 project=None;nodes={};messages=[]
 try:
  project=api('/projects',{'name':'live-demo-port-security-gns3-'+uuid.uuid4().hex[:6]});pid=project['project_id'];prefix='/projects/'+pid
  (HERE/'owned-project.json').write_text(json.dumps(project,indent=2))
  for i,(name,template) in enumerate(required.items()):
   nodes[name]=api(prefix+'/templates/'+byname[template]['template_id'],{'name':name,'x':i*180,'y':0})
  for a,pa,b,pb in [('CLIENT',0,'SW1',1),('SW1',0,'R1',0),('R1',1,'SERVER',0)]:
   api(prefix+'/links',{'nodes':[{'node_id':nodes[a]['node_id'],'adapter_number':pa,'port_number':0},{'node_id':nodes[b]['node_id'],'adapter_number':pb,'port_number':0}]})
  api(prefix+'/nodes/start',{},'POST')
  (HERE/'owned-nodes.json').write_text(json.dumps(nodes,indent=2))
  for name,n in nodes.items():print(f"{name}: telnet 127.0.0.1 {n['console']} — {required[name]}")
  print('Wait for boot. Follow README.md for preflight and command sequence.')
  print('This process owns only project',pid)
  input('Press Enter after the lab to stop and delete this project, or use Ctrl-C. ')
 finally:
  if project:
   prefix='/projects/'+project['project_id']
   for n in api(prefix+'/nodes'):
    api(prefix+'/nodes/'+n['node_id']+'/stop',{},'POST');messages.append('Stopped '+n['name'])
   api(prefix+'/close',{},'POST');api(prefix,None,'DELETE');messages.append('Deleted '+project['project_id'])
   after=api('/projects');messages.append('Owned project absent: '+str(project['project_id'] not in {x['project_id'] for x in after}))
  (HERE/'cleanup.txt').write_text('\n'.join(messages)+'\n')
  print('\n'.join(messages))
if __name__=='__main__':main()
