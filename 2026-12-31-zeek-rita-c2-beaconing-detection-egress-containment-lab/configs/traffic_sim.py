#!/usr/bin/env python3
"""Generate real TLS/HTTPS flows across routed MikroTik gateway."""
import ssl, urllib.request, time, random, sys

mode = sys.argv[1]
count = int(sys.argv[2]) if len(sys.argv) > 2 else 45
ctx = ssl._create_unverified_context()

def fetch(url, host_hdr):
    req = urllib.request.Request(url, headers={'Host': host_hdr, 'User-Agent': 'Mozilla/5.0'})
    with urllib.request.urlopen(req, context=ctx, timeout=4) as r:
        return r.status, len(r.read())

random.seed(20261231)
ok = 0
if mode == 'c2':
    for i in range(count):
        t0 = time.monotonic()
        try:
            st, n = fetch('https://cdn-sync.example.invalid:8443/api/v1/sync', 'cdn-sync.example.invalid')
            if st == 200: ok += 1
        except Exception:
            pass
        dt = 1.50 + random.uniform(-0.04, 0.04) - (time.monotonic() - t0)
        if i + 1 < count and dt > 0: time.sleep(dt)
elif mode == 'poller':
    for i in range(count):
        t0 = time.monotonic()
        try:
            st, n = fetch('https://healthcheck.corp-partner.example:443/healthz', 'healthcheck.corp-partner.example')
            if st == 200: ok += 1
        except Exception:
            pass
        dt = 2.00 + random.uniform(-0.02, 0.02) - (time.monotonic() - t0)
        if i + 1 < count and dt > 0: time.sleep(dt)
elif mode == 'normal':
    delays = [0.2, 0.3, 0.5, 4.8, 0.25, 8.9, 1.1, 0.3, 12.4, 0.4, 6.2, 0.2, 0.35, 11.1, 2.7, 0.2, 7.6, 0.5, 5.4, 0.3]
    sizes  = [320, 48000, 1200, 29000, 450, 62000, 1800, 51000, 620, 37000, 900, 55000, 410, 44000, 2200, 59000, 750, 31000, 500, 46000]
    for i in range(min(count, len(delays))):
        try:
            st, n = fetch(f'https://portal.corp-partner.example:443/page?sz={sizes[i]}', 'portal.corp-partner.example')
            if st == 200: ok += 1
        except Exception:
            pass
        if i + 1 < min(count, len(delays)): time.sleep(delays[i])
print(f'{mode}: completed {ok}/{count}')
