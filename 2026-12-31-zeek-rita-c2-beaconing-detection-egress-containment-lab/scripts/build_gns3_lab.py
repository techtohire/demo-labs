#!/usr/bin/env python3
"""Recreate the 9-node Zeek + RITA v5.1.2 + MikroTik CHR 7.25.1 GNS3 topology."""
import json, os, urllib.request

GNS3_SERVER = os.environ.get('GNS3_SERVER', 'http://127.0.0.1:3080').rstrip('/')
PROJECT_NAME = os.environ.get('GNS3_PROJECT', 'ag-demo-zeek-rita-c2-beaconing')

def api(method, path, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(f'{GNS3_SERVER}/v2{path}', data=data,
                                 headers={'Content-Type': 'application/json'}, method=method)
    with urllib.request.urlopen(req, timeout=60) as r:
        raw = r.read()
        return json.loads(raw) if raw else {}

def main():
    ts = {t['name']: t['template_id'] for t in api('GET', '/templates')}
    host_tid = ts['AG-Zeek-Lab-Host']
    zeek_tid = ts['AG-Zeek-8-Sensor']
    mt_tid = ts['MikroTik CHR 7.25.1 - LabForge']
    sw_tid = ts['Ethernet switch']
    proj = api('POST', '/projects', {'name': PROJECT_NAME})
    pid = proj['project_id']
    def add(tid, name, x, y):
        return api('POST', f'/projects/{pid}/templates/{tid}', {'name': name, 'x': x, 'y': y})
    n = {
        'Compromised-Host': add(host_tid, 'Compromised-Host', -420, -160),
        'Normal-User':      add(host_tid, 'Normal-User', -420, 0),
        'Legit-Poller':     add(host_tid, 'Legit-Poller', -420, 160),
        'Tap-Bridge':       add(host_tid, 'Tap-Bridge', -160, 0),
        'Zeek-RITA-Sensor': add(zeek_tid, 'Zeek-RITA-Sensor', -160, 220),
        'MikroTik-Edge-GW': add(mt_tid,   'MikroTik-Edge-GW', 100, 0),
        'WAN-Switch':       api('POST', f'/projects/{pid}/nodes', {'name': 'WAN-Switch', 'node_type': 'ethernet_switch', 'compute_id': 'local', 'x': 320, 'y': 0}),
        'External-C2':      add(host_tid, 'External-C2', 540, -120),
        'Legit-Web':        add(host_tid, 'Legit-Web', 540, 120),
    }
    def wire(a, ap, b, bp):
        na = {'node_id': n[a]['node_id'], 'adapter_number': ap[0], 'port_number': ap[1]}
        nb = {'node_id': n[b]['node_id'], 'adapter_number': bp[0], 'port_number': bp[1]}
        api('POST', f'/projects/{pid}/links', {'nodes': [na, nb]})
    wire('Compromised-Host', (0,0), 'Tap-Bridge', (0,0))
    wire('Normal-User',      (0,0), 'Tap-Bridge', (1,0))
    wire('Legit-Poller',     (0,0), 'Tap-Bridge', (2,0))
    wire('Tap-Bridge',       (3,0), 'MikroTik-Edge-GW', (0,0))
    wire('Tap-Bridge',       (4,0), 'Zeek-RITA-Sensor', (0,0))
    wire('MikroTik-Edge-GW', (1,0), 'WAN-Switch', (0,0))
    wire('WAN-Switch',       (0,1), 'External-C2', (0,0))
    wire('WAN-Switch',       (0,2), 'Legit-Web', (0,0))
    print(f'Created GNS3 project {PROJECT_NAME} ({pid}) with {len(n)} nodes.')

if __name__ == '__main__':
    main()
