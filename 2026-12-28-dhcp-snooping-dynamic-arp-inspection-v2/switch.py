"""Single broadcast domain. Only for the three isolated lab links."""
import json, socket, select, time
from pathlib import Path
from collections import Counter

policy = json.load(open('policy.json'))
ports = {}
for name in policy:
    assert name in ('p1','p2','p3')
    s = socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.htons(3))
    s.bind((name, 0))
    ports[s] = name
bindings, pending, counts = {}, {}, Counter()
state = Path('/run/bindings')
reset = Path('/run/forget')

def save():
    state.write_text('PORT  MAC                ADDRESS        LEFT(s)\n' + ''.join(
        f'{p:5} {m}  {a:14} {int(t-now)}\n' for (p,m),(a,t) in bindings.items()))
    Path('/run/counts').write_text(''.join(f'{k:32} {v}\n' for k,v in sorted(counts.items())))

def options(data):
    result = {}
    while data:
        code, data = data[0], data[1:]
        if code == 255: break
        if not code: continue
        size = data[0]
        result[code], data = data[1:1+size], data[1+size:]
    return result

def inspect(p, f):
    trusted = policy[p] == 'trusted'
    src = f[6:12].hex(':')
    if f[12:14] == b'\x08\x06':
        sha = f[22:28].hex(':')
        addr = socket.inet_ntoa(f[28:32])
        info = f'{sha} {addr} op={int.from_bytes(f[20:22],"big")}'
        if trusted: return 'PASS ARP trusted', info
        row = bindings.get((p,sha))
        if src != sha or not row or row[0] != addr:
            return 'DROP ARP mismatch', info
        return 'PASS ARP match', info
    if f[12:14] != b'\x08\x00' or f[23] != 17: return 'OTHER',''
    u = 14 + (f[14] & 15)*4
    sport = int.from_bytes(f[u:u+2],'big')
    if sport not in (67,68): return 'OTHER',''
    b = f[u+8:]
    opt = options(b[240:])
    kind = {1:'DISCOVER',2:'OFFER',3:'REQUEST',5:'ACK',6:'NAK'}.get(opt[53][0],'DHCP')
    mac, xid = b[28:34].hex(':'), b[4:8].hex()
    ip = socket.inet_ntoa(b[16:20])
    info = f'xid={xid} {mac} yiaddr={ip}'
    if sport == 67:
        if not trusted: return 'DROP '+kind, info
        if kind == 'ACK':
            edge, stamp = pending.pop((mac,xid))
            lease = int.from_bytes(opt[51],'big')
            if now-stamp > 15 or not lease: return 'DROP stale ACK', info
            bindings[edge,mac] = ip, now+lease
            info += f' -> {edge}'
    elif src != mac: return 'DROP identity', info
    elif kind == 'REQUEST': pending[mac,xid] = p,now
    return 'PASS '+kind, info

while True:
    ready = select.select(list(ports),[],[],0.5)[0]
    now = time.monotonic()
    if reset.exists():
        bindings.clear()
        reset.unlink()
    bindings = {k:v for k,v in bindings.items() if v[1] > now}
    for s in ready:
        f, meta = s.recvfrom(65535)
        if meta[2] == socket.PACKET_OUTGOING: continue
        p = ports[s]
        try: action, detail = inspect(p,f)
        except (IndexError,KeyError,OSError): action,detail = 'DROP invalid',''
        if action != 'OTHER':
            counts[p+' '+action] += 1
            print(p,action,detail,flush=True)
        if not action.startswith('DROP'):
            for dst in ports:
                if dst != s: dst.send(f)
    save()
