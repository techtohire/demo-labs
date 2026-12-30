"""Create only this real GNS3 lab. Enter/Ctrl-C triggers finally cleanup."""
import json, urllib.request, uuid, pathlib, subprocess
BASE='http://127.0.0.1:3080/v2/'
HERE=pathlib.Path(__file__).resolve().parent

def api(method,path,data=None):
    req=urllib.request.Request(BASE+path,method=method,data=json.dumps(data).encode() if data is not None else None,headers={'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=180) as r:
        b=r.read();return json.loads(b) if b else None

def main():
    templates=api('GET','templates')
    (HERE/'BUILD_NOTES.txt').write_text('Available templates:\n'+'\n'.join(t['name'] for t in templates)+'\n')
    baseline=api('GET','projects');(HERE/'projects-before.json').write_text(json.dumps(baseline,indent=2))
    docker_commands=[['docker','ps','-a','--no-trunc','--format','{{.ID}}\t{{.Names}}\t{{.Status}}'],['docker','network','ls','--no-trunc','--format','{{.ID}}\t{{.Name}}\t{{.Driver}}']]
    for name,args in zip(['containers','networks'],docker_commands):
        r=subprocess.run(args,capture_output=True,text=True);(HERE/(name+'-before.txt')).write_text(r.stdout+r.stderr)
    project=None
    try:
        specs=[('ZBF-R1','Cisco IOSv 15.9.3-M12 (CML)',0,0),('INSIDE','CML Alpine 3.23.3 Host',-300,0),('DMZ','CML Alpine 3.23.3 Host',0,200),('OUTSIDE-HOST','CML Alpine 3.23.3 Host',300,200),('OUTSIDE-SW','Ethernet switch',300,0),('INTERNET-NAT','NAT',500,0)]
        byname={t['name']:t for t in templates}
        for _,template,_,_ in specs:
            if template not in byname:raise RuntimeError('Existing template missing: '+template)
        project=api('POST','projects',{'name':'live-demo-zone-based-firewall-gns3-'+uuid.uuid4().hex[:6]});pid=project['project_id'];nodes={}
        for name,template,x,y in specs:
            t=byname[template]
            if t['builtin']:n=api('POST',f'projects/{pid}/nodes',{'name':name,'node_type':t['template_type'],'compute_id':'local','x':x,'y':y})
            else:n=api('POST',f'projects/{pid}/templates/'+t['template_id'],{'name':name,'x':x,'y':y})
            nodes[name]=n
        for a,ap,b,bp in [('ZBF-R1',0,'INSIDE',0),('ZBF-R1',1,'DMZ',0),('ZBF-R1',2,'OUTSIDE-SW',0),('OUTSIDE-HOST',0,'OUTSIDE-SW',1),('INTERNET-NAT',0,'OUTSIDE-SW',2)]:
            ends=[{'node_id':nodes[n]['node_id'],'adapter_number':0 if n in ['OUTSIDE-SW','INTERNET-NAT'] else port,'port_number':port if n=='OUTSIDE-SW' else 0} for n,port in [(a,ap),(b,bp)]]
            api('POST',f'projects/{pid}/links',{'nodes':ends})
        (HERE/'created-project.json').write_text(json.dumps({'project':project,'nodes':nodes},indent=2))
        api('POST',f'projects/{pid}/nodes/start',{})
        print('Project:',project['name'])
        for name,n in nodes.items():
            if n.get('console'):print(name,': telnet 127.0.0.1',n['console'])
        print('Follow README.md for real-router preflight, host setup and verification.')
        input('Keep this process open. Press Enter to delete ONLY this demo project. ')
    finally:
        lines=[]
        if project:
            pid=project['project_id']
            for method,path in [('POST',f'projects/{pid}/nodes/stop'),('POST',f'projects/{pid}/close'),('DELETE',f'projects/{pid}')]:
                try:api(method,path,{} if method=='POST' else None);lines.append(method+' '+path+' OK')
                except Exception as e:lines.append('Cleanup error: '+str(e))
        remaining={p['project_id'] for p in api('GET','projects')}
        lines.append('Baseline projects retained: '+str({p['project_id'] for p in baseline}<=remaining))
        lines.append('Demo absent: '+str(not project or project['project_id'] not in remaining))
        lines.append('This QEMU/built-in topology creates no Docker containers or networks.')
        for args in docker_commands:
            r=subprocess.run(args,capture_output=True,text=True);lines.append(r.stdout+r.stderr)
        (HERE/'cleanup.txt').write_text('\n'.join(lines));print('\n'.join(lines[:5]))
if __name__=='__main__':main()
