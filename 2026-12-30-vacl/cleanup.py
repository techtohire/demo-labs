#!/usr/bin/env python3
"""Delete only the project identified by this directory's vacl-state.json."""
import json,pathlib,urllib.request
p=pathlib.Path('vacl-state.json');s=json.loads(p.read_text());base=s['server']+'/v2/projects/'+s['project_id']
with urllib.request.urlopen(base) as r:project=json.load(r)
if project['name']!=s['name'] or not project['name'].startswith('live-demo-vacl-gns3-'):raise SystemExit('Project identity mismatch; refusing cleanup.')
try:
 for endpoint in ['/nodes/stop','/close']:
  with urllib.request.urlopen(urllib.request.Request(base+endpoint,method='POST')) as r:r.read()
finally:
 with urllib.request.urlopen(urllib.request.Request(base,method='DELETE')) as r:r.read()
print('Deleted owned project',s['project_id'])
