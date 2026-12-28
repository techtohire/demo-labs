import json,os,time,urllib.request
requests={
 'net':'On ether2 make staff VLAN 10 and guest VLAN 20. Give staff 10.55.10.1/24 and guest 10.55.20.1/24.',
 'wall':'Drop forwarded traffic from guest to staff and from staff to guest. Leave traffic to the router alone.',
 'reject':'Allow forwarded traffic from guest to staff.'}
def plan(key):
 fields={'net':['staff_tag','guest_tag','staff_address','guest_address','parent'],
 'wall':['chain','action','first_from','first_to','second_from','second_to'],
 'reject':['chain','action','first_from','first_to']}[key]
 schema=dict(type='object',properties={f:dict(type='integer' if f.endswith('tag') else 'string') for f in fields},required=fields,additionalProperties=False)
 prompt=requests[key]+' Return only JSON for RouterOS using these fields in order: '+', '.join(fields)+'. Use lower case interface names staff and guest. For firewall use forward, accept or drop. Preserve the order in my request.'
 body=dict(model='qwen4-uncensored:latest',messages=[dict(role='user',content=prompt)],stream=False,think=False,format=schema,options=dict(temperature=0,num_predict=240))
 for n in range(3):
  for url in os.environ['OLLAMA_BASE_URL'].split(','):
   try:
    req=urllib.request.Request(url.rstrip('/')+'/api/chat',json.dumps(body).encode(),{'Content-Type':'application/json'})
    with urllib.request.urlopen(req,timeout=900) as r:
     response=json.load(r)
    assert response['model']==body['model']
    return json.loads(response['message']['content'])
   except Exception as err:print('Request failed',type(err).__name__,flush=True)
  time.sleep(12*(n+1))
 raise RuntimeError('Model did not answer')
if __name__=='__main__':
 for key in requests: print(key,plan(key),flush=True)
