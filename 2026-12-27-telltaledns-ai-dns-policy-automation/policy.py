"""Run with Python 3 on Windows in a fresh lab."""
import os, json, secrets, subprocess, time, urllib.request as web
from http.cookiejar import CookieJar

server = 'http://127.0.0.1:13580'
model = 'qwen4-uncensored:latest'
jar = CookieJar()
admin = web.build_opener(web.HTTPCookieProcessor(jar))
scopes = ['config:read'] + ['config:write:'+k for k in ('groups','rules','records')]

def send(url, data=None, headers=None, client=web.build_opener(), timeout=30):
    body = None if data is None else json.dumps(data).encode()
    req = web.Request(url, body, {'Content-Type':'application/json',
                       'Accept':'application/json, text/event-stream', **(headers or {})})
    with client.open(req, timeout=timeout) as reply:
        raw = reply.read().decode()
        if raw.startswith('event:') or raw.startswith('data:'):
            raw = next(s[5:] for s in raw.splitlines() if s.startswith('data:'))
        return json.loads(raw) if raw.strip() else {}

def operator(path, data=None):
    return send(server+'/api/v1/'+path, data, {'x-csrf-token':csrf}, admin)

def setup():
    global csrf, token
    code = subprocess.check_output(['wsl.exe','-d','Ubuntu-24.04','--','docker','exec',
        'telltaledns-demo-dns','telltale','auth','setup-token'], text=True).strip()
    csrf = ''
    csrf = operator('auth/setup',dict(username='admin',password=secrets.token_urlsafe(24)+'9aA!',
                                      setupToken=code))['csrfToken']
    token = operator('tokens',dict(name='lesson',kind='agent',scopes=scopes))['token']
    print('Approval account ready. Agent permissions')
    for scope in scopes: print(' ',scope)

def rpc(method, **params):
    obj = dict(jsonrpc='2.0',method=method,params=params)
    if not method.startswith('notifications/'): obj['id']=secrets.randbelow(999999)
    r = send(server+'/mcp',obj,{'Authorization':'Bearer '+token})
    if 'error' in r: raise ValueError(r['error'])
    return r.get('result',{})

def connect():
    global tools
    info = rpc('initialize',protocolVersion='2025-06-18',capabilities={},
               clientInfo=dict(name='policy-lesson',version='1'))
    rpc('notifications/initialized')
    tools = {t['name']:t for t in rpc('tools/list')['tools']}
    print('Connected to',info['serverInfo']['name'])
    print(len(tools),'tools found')
    print('Model selected',model)

def call(tool, **args):
    r = rpc('tools/call',name=tool,arguments=args)
    if r.get('isError'): raise ValueError(r['content'][0]['text'])
    return r.get('structuredContent') or json.loads(r['content'][0]['text'])

# Each request has an independent check. The model must supply every value.
cases = [
 ('Create a group named staff for network 10.203.67.0/25.', 'update_group',
  dict(name='staff',networks=['10.203.67.0/25'])),
 ('Create a group named guest for network 10.203.67.128/25.', 'update_group',
  dict(name='guest',networks=['10.203.67.128/25'])),
 ('Block example.org for guest only.', 'block_domain',
  dict(domain='example.org',groups=['guest'])),
 ('Set desk.home.arpa to one A record of 10.203.67.10 for both groups.', 'set_local_name',
  dict(name='desk.home.arpa',records=[dict(type='A',value='10.203.67.10')])),
 ('Block example.net for staff only.', 'block_domain',
  dict(domain='example.net',groups=['staff'])),
 ('Create a schedule named quiet to block all lookups daily from 00:00 to 23:59 in UTC.', 'set_schedule',
  dict(name='quiet',action='block_all',tz='UTC',windows=[dict(days=['daily'],start='00:00',end='23:59')])),
 ('For group named guest set schedules to just quiet.', 'update_group',
  dict(name='guest',schedules=['quiet']))]

def propose(index):
    prompt, action, expected = cases[index-1]
    name = 'plan_'+action
    schema = tools[name]['inputSchema']
    fields = {k:schema['properties'][k] for k in expected}
    for field in fields.values(): field.pop('description',None)
    if 'windows' in fields:
        fields['windows']['items']['properties']['days']['items']['enum']=['daily','weekdays','weekends']
    if 'name' in fields:
        fields['name']['enum']=['staff','guest','quiet','desk.home.arpa']
    if 'schedules' in fields:
        fields['schedules']['items']['enum']=['quiet','work','break']
    format_spec = dict(type='object',properties=fields,required=list(fields),additionalProperties=False)
    messages = [dict(role='system',content='Return only the requested tool arguments as JSON. Use the literal group and schedule names without prefixes. Name is the object being edited. For daily use days ["daily"]. Block all means block_all. For selected services use block_services. Omit optional record fields.'),
                dict(role='user',content=prompt)]
    for delay in (0,12,35):
        time.sleep(delay)
        try:
            result = send(os.environ['OLLAMA_BASE_URL'].rstrip('/')+'/api/chat',
                dict(model=model,messages=messages,format=format_spec,think=False,
                     stream=False,options=dict(temperature=0,num_predict=350)),timeout=900)
            assert result['model']==model
            args = json.loads(result['message']['content'])
            if args==expected: break
            print('Values differ from the request. No tool called.')
        except (OSError,ValueError):
            print('No usable reply. Waiting before trying again.')
    else: raise RuntimeError('No matching answer')
    print('Model values checked for',name)
    for key,value in args.items(): print(' ',key,'=',json.dumps(value))
    plan = call(name,reason=prompt,**args)
    if plan['state']!='pending' or plan['preview']['applied'] is not False:
        raise RuntimeError('Expected a pending plan')
    print('Preview from TelltaleDNS')
    print(plan['summary'])
    print('State',plan['state'],'| Applied',plan['preview']['applied'])
    return plan['planId']

def decide(pid,choice):
    if choice not in ('approve','reject'): raise ValueError('Choose approve or reject')
    operator('plans/'+pid+'/'+choice,{})
    print('Operator decision',choice)

def apply(pid):
    print('Server state',call('apply_plan',planId=pid)['state'])

def audit():
    for row in operator('audit?limit=80')['items']:
        if row['actor'].startswith('agent:'):
            print(row['action'],row['actor'])
            print(' ',row['reason'])

def main():
    setup()
    connect()
    for i,(prompt,*_) in enumerate(cases,1):
        print(prompt)
        if input('Type plan to ask the model > ')!='plan': break
        pid=propose(i)
        choice=input('approve or reject > ')
        decide(pid,choice)
        if choice=='approve' and input('Type apply to save > ')=='apply': apply(pid)
        input('Check with dig in a second window. Enter to continue ')
    audit()

if __name__=='__main__': main()
