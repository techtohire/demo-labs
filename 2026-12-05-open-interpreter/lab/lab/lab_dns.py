#!/usr/bin/env python3
"""Minimal lab-only authoritative DNS (A records) on 127.0.0.1:5353.
Reads records from a JSON config file; SIGHUP reloads. LAB ONLY - synthetic .test zone."""
import json, signal, socket, struct, sys, os
CONF = sys.argv[1] if len(sys.argv) > 1 else "sandbox/dns_records.json"
records = {}
def load():
    global records
    with open(CONF) as f:
        records = {k.rstrip('.').lower()+'.': v for k, v in json.load(f).items()}
    sys.stderr.write(f"[dns] loaded {len(records)} records from {CONF}\n"); sys.stderr.flush()
signal.signal(signal.SIGHUP, lambda *a: load())
load()
def parse_name(data, off):
    labels = []
    while True:
        l = data[off]; off += 1
        if l == 0: break
        labels.append(data[off:off+l].decode()); off += l
    return ".".join(labels)+".", off
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.bind(("127.0.0.1", 5353))
sys.stderr.write("[dns] listening 127.0.0.1:5353\n"); sys.stderr.flush()
while True:
    data, addr = s.recvfrom(512)
    tid = data[:2]; qname, off = parse_name(data, 12)
    qtype, qclass = struct.unpack(">HH", data[off:off+4]); off += 4
    q = data[12:off]
    ip = records.get(qname.lower())
    if qtype == 1 and ip:
        flags = b"\x81\x80"; counts = struct.pack(">HHHH", 1, 1, 0, 0)
        ans = b"\xc0\x0c" + struct.pack(">HHIH", 1, 1, 30, 4) + socket.inet_aton(ip)
        resp = tid + flags + counts + q + ans
    else:
        flags = b"\x81\x83"; counts = struct.pack(">HHHH", 1, 0, 0, 0)  # NXDOMAIN
        resp = tid + flags + counts + q
    s.sendto(resp, addr)
