#!/usr/bin/env python3
"""Own one isolated lab, and delete it in finally. Python standard library only."""
import argparse,json,time,urllib.request,urllib.error

def main():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('--server',default='http://127.0.0.1:3080',help='GNS3 server URL')
 args=p.parse_args();base=args.server.rstrip('/')+'/v2';project=None
 def api(method,path,data=None):
  req=urllib.request.Request(base+path,method=method,data=json.dumps(data).encode() if data is not None else None,headers={'Content-Type':'application/json'})
  with urllib.request.urlopen(req,timeout=120) as response:
   body=response.read();return json.loads(body) if body else None
 try:
  templates={t['name']:t for t in api('GET','/templates')}
  router='Cisco IOSv 15.9.3-M12 (CML)';host='CML Alpine 3.23.3 Host'
  for name in [router,host]:
   if name not in templates:raise RuntimeError('Required installed template missing: '+name)
   print(name,templates[name].get('hda_disk_image'))
  project=api('POST','/projects',{'name':'live-demo-control-plane-policing-v2-'+str(int(time.time()))})
  path='/projects/'+project['project_id'];nodes={}
  print('Owned project:',project['project_id'])
  for role,name,x in [('router',router,0),('source',host,-250),('receiver',host,250)]:
   nodes[role]=api('POST',path+'/templates/'+templates[name]['template_id'],{'name':'CoPP-'+role,'x':x,'y':0})
  for i,role in enumerate(['source','receiver']):
   api('POST',path+'/links',{'nodes':[{'node_id':nodes['router']['node_id'],'adapter_number':i,'port_number':0},{'node_id':nodes[role]['node_id'],'adapter_number':0,'port_number':0}]})
  for role,node in nodes.items():
   api('POST',path+'/nodes/'+node['node_id']+'/start')
   print(role,'console:',node.get('console_host','server'),node['console'])
  print('Configure and test through these consoles. Keep this process running.')
  input('Press Enter when finished to stop and delete only this project. ')
 finally:
  if project:
   path='/projects/'+project['project_id'];errors=[]
   for method,suffix in [('POST','/nodes/stop'),('POST','/close'),('DELETE','')]:
    try:api(method,path+suffix);print('Cleanup OK:',method,path+suffix)
    except Exception as exc:errors.append(str(exc));print('Cleanup error:',exc)
   if errors:raise RuntimeError('Cleanup incomplete; inspect the owned project ID above.')
if __name__=='__main__':main()
