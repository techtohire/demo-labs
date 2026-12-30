#!/usr/bin/env python3
"""Build only this isolated lab, verify it, and remove it on exit."""
from runtime import *
import uuid
pid=None; consoles={}
def stop_on_term(*args):raise KeyboardInterrupt()
signal.signal(signal.SIGTERM,stop_on_term)
try:
 templates=api('GET','/templates')
 (WORK/'templates.json').write_text(json.dumps(templates,indent=2))
 (WORK/'BUILD_NOTES.txt').write_text('Available templates:\n'+'\n'.join(t['name'] for t in templates))
 (WORK/'projects-before.json').write_text(json.dumps(api('GET','/projects'),indent=2))
 for args,name in [(['docker','ps','-a','--no-trunc'],'docker'),(['docker','network','ls','--no-trunc'],'networks')]:
  (WORK/(name+'-before.txt')).write_text(subprocess.check_output(args,text=True))
 ids={t['name']:t['template_id'] for t in templates}
 router='Cisco IOSv 15.9.3-M12 (CML)';host='CML Alpine 3.23.3 Host'
 for name in [router,host]:
  if name not in ids:raise RuntimeError('Required real template missing: '+name)
 p=api('POST','/projects',{'name':'live-demo-bgp-route-flap-dampening-gns3-'+uuid.uuid4().hex[:6]});pid=p['project_id'];nodes={}
 for name,x,y,template in [('ISP',-160,0,router),('CUST',160,0,router),('ISP-HOST',-320,160,host),('CUST-HOST',320,160,host)]:
  nodes[name]=api('POST',f'/projects/{pid}/templates/{ids[template]}',{'name':name,'x':x,'y':y})
 for a,ap,b,bp in [('ISP',0,'CUST',0),('ISP',1,'ISP-HOST',0),('CUST',1,'CUST-HOST',0)]:
  api('POST',f'/projects/{pid}/links',{'nodes':[{'node_id':nodes[a]['node_id'],'adapter_number':ap,'port_number':0},{'node_id':nodes[b]['node_id'],'adapter_number':bp,'port_number':0}]})
 (WORK/'lab-state.json').write_text(json.dumps({'project':p,'nodes':nodes},indent=2))
 api('POST',f'/projects/{pid}/nodes/start')
 for name,node in nodes.items():
  c=Console(node);consoles[name]=c;c.boot('HOST' in name)
 # Verify support on the real router before applying the scenario.
 c=consoles['ISP'];c.config(['terminal length 0','configure terminal','router bgp 65001'])
 c.c.send('bgp dampening ?');time.sleep(3);help1=c.drain();c.c.send('\x15');time.sleep(1);c.cmd('end')
 c.c.send('show ip bgp dampening ?');time.sleep(3);help2=c.drain();c.c.send('\x15\r');time.sleep(1)
 if 'route-map' not in help1 or 'dampened-paths' not in help2:raise RuntimeError('Required IOS dampening CLI not available')
 with (WORK/'BUILD_NOTES.txt').open('a') as f:f.write('\nPreflight CLI:\n'+help1+'\n'+help2)
 for name,c in consoles.items():c.config((LAB/(name+'.txt')).read_text().splitlines())
 for _ in range(24):
  summary=consoles['ISP'].cmd('show ip bgp summary')
  if any(line.strip().startswith('10.0.0.2') and line.split()[-1]=='3' for line in summary.splitlines()):
   print(summary);break
  time.sleep(5)
 else:raise RuntimeError('Three customer prefixes did not converge')
 result=consoles['ISP-HOST'].cmd('ping -c 4 -W 1 10.20.20.10');print(result)
 if '4 packets transmitted, 4 packets received' not in result:raise RuntimeError('Traffic baseline did not pass')
 consoles['ISP'].config((LAB/'dampening.txt').read_text().splitlines())
 for _ in range(18):
  out=consoles['ISP'].cmd('show ip bgp dampening parameters')
  if 'Suppress penalty' in out:print(out);break
  time.sleep(10)
 else:raise RuntimeError('Dampening did not become operational')
 print('\nLive consoles:')
 for name,n in nodes.items():print(name,'telnet 127.0.0.1',n['console'])
 print('Use exercise.py from another terminal, or configure these consoles directly.')
 input('Press Enter here when finished to stop and delete only this lab: ')
finally:
 try:
  for c in consoles.values():c.close()
 finally:
  cleanup(pid)
