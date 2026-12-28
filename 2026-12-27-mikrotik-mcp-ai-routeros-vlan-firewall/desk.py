import mcp,os,sys,asyncio,json,paramiko
from pathlib import Path
from policy import requests,plan
def server(read=True):
 env=dict(os.environ,MIKROTIK_HOST='127.0.0.1',MIKROTIK_PORT='13622',MIKROTIK_USERNAME='admin',MIKROTIK_PASSWORD=os.environ['LAB_PASSWORD'],MIKROTIK_READ_ONLY=str(read))
 return mcp.Client(mcp.StdioServerParameters(command=str(Path(sys.executable).with_name('mcp-server-mikrotik.exe')),env=env))
async def call(c,name,args={}):
 r=await c.call_tool(name,args)
 return '\n'.join(x.text for x in r.content).replace('\r','').strip()
async def look():
 async with server() as c:
  names=[t.name for t in (await c.list_tools()).tools]
  print(len(names),'tools. Can create a network?', 'create_vlan_interface' in names)
  for name in ('list_vlan_interfaces','list_ip_addresses','list_filter_rules'):
   print(await call(c,name))
def translate(k,d):
 if k=='net':
  return [('create_vlan_interface',dict(name=n,vlan_id=d[n+'_tag'],interface=d['parent'])) for n in ('staff','guest')]+[('add_ip_address',dict(address=d[n+'_address'],interface=n)) for n in ('staff','guest')]
 return [('create_filter_rule',dict(chain=d['chain'],action=d['action'],in_interface=d[i+'_from'],out_interface=d[i+'_to'])) for i in (['first'] if k=='reject' else ['first','second'])]
def preview(k):
 print(requests[k],flush=True)
 d=plan(k)
 safe={'net':dict(staff_tag=10,guest_tag=20,parent='ether2',staff_address='10.55.10.1/24',guest_address='10.55.20.1/24'),
 'wall':dict(chain='forward',action='drop',first_from='guest',first_to='staff',second_from='staff',second_to='guest'),
 'reject':dict(chain='forward',action='accept',first_from='guest',first_to='staff')}
 if d!=safe[k]:raise ValueError('Outside the lesson plan')
 calls=translate(k,d)
 for name,args in calls:print(name,*[f'{a}={b}' for a,b in args.items()])
 if k=='reject':
  print('Refused. Guest access to staff is outside the policy.')
  return []
 return calls
async def apply(calls):
 async with server(False) as c:
  for name,args in calls:
   result=await call(c,name,args)
   print(result.splitlines()[0],flush=True)
   if 'successfully' not in result:raise ValueError(result)
def console(cmd):
 with paramiko.SSHClient() as c:
  c.set_missing_host_key_policy(paramiko.AutoAddPolicy())
  c.connect('127.0.0.1',13622,'admin',os.environ['LAB_PASSWORD'],look_for_keys=False,allow_agent=False)
  print(c.exec_command(cmd)[1].read().decode().replace('\r','').strip())
if __name__=='__main__':
 k=sys.argv[1]
 if k=='look':asyncio.run(look())
 elif k.startswith('/'):console(k)
 else:
  calls=preview(k)
  if calls and input('Type approve to send these changes: ')=='approve':
   print('Approved. Sending the reviewed plan.',flush=True)
   asyncio.run(apply(calls))
