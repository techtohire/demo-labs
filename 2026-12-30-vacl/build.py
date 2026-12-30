#!/usr/bin/env python3
"""Create only this VACL topology from existing GNS3 templates. No images included."""
import argparse,json,pathlib,urllib.request,uuid
ap=argparse.ArgumentParser();ap.add_argument('--server',default='http://127.0.0.1:3080');args=ap.parse_args()
def api(method,path,data=None):
 req=urllib.request.Request(args.server+'/v2'+path,None if data is None else json.dumps(data).encode(),{'Content-Type':'application/json'},method=method)
 with urllib.request.urlopen(req,timeout=180) as r:
  raw=r.read();return json.loads(raw) if raw else None
statefile=pathlib.Path('vacl-state.json')
if statefile.exists():raise SystemExit('vacl-state.json already exists; retain or clean up that project first.')
templates=api('GET','/templates');pathlib.Path('template-inventory.txt').write_text('\n'.join(t['name'] for t in templates)+'\n');lookup={t['name']:t['template_id'] for t in templates}
sw='Cisco IOSvL2 2020 (CML)';router='Cisco IOSv 15.9.3-M12 (CML)';host='CML Alpine 3.23.3 Host'
for t in [sw,router,host]:
 if t not in lookup:raise SystemExit('Missing required template: '+t)
p=api('POST','/projects',{'name':'live-demo-vacl-gns3-'+uuid.uuid4().hex[:6],'auto_close':False});pid=p['project_id'];nodes={}
try:
 for name,t,x,y in [('SW1',sw,-100,0),('R1',router,450,0),('CLIENT',host,-650,-220),('WEB',host,-650,0),('ATTACKER',host,-650,220),('REMOTE',host,450,220)]:
  nodes[name]=api('POST',f'/projects/{pid}/templates/{lookup[t]}',{'name':name,'x':x,'y':y})
  api('PUT',f'/projects/{pid}/nodes/{nodes[name]["node_id"]}',{'label':{'text':name,'x':0,'y':-60,'style':'font-family: Arial;font-size: 22;font-weight: bold;fill: #000000;'}})
 for left,a,right in [('SW1',0,'CLIENT'),('SW1',1,'WEB'),('SW1',2,'ATTACKER'),('SW1',3,'R1'),('SW1',4,'REMOTE')]:
  link=api('POST',f'/projects/{pid}/links',{'nodes':[{'node_id':nodes[left]['node_id'],'adapter_number':a,'port_number':0},{'node_id':nodes[right]['node_id'],'adapter_number':0,'port_number':0}]})
  for end in link['nodes']:
   is_switch=end['node_id']==nodes['SW1']['node_id']
   label=f'Gi{a//4}/{a%4}' if is_switch else ('Gi0/0' if right=='R1' else 'eth0')
   end['label']={'text':label,'style':'font-family: Arial;font-size: 16;font-weight: bold;fill: #000000;'}
  api('PUT',f"/projects/{pid}/links/{link['link_id']}",{'nodes':link['nodes']})
 statefile.write_text(json.dumps({'server':args.server,'project_id':pid,'name':p['name'],'nodes':nodes},indent=2))
 api('POST',f'/projects/{pid}/nodes/start')
 for name,n in nodes.items():print(name,'telnet 127.0.0.1',n['console'])
except BaseException:
 try:api('POST',f'/projects/{pid}/nodes/stop');api('POST',f'/projects/{pid}/close')
 finally:api('DELETE',f'/projects/{pid}')
 raise
