#!/usr/bin/env python3
"""Generate a synthetic lab PCAP for SOC/DFIR demos. All addresses are documentation/
lab ranges. No real third-party systems are contacted."""
from pathlib import Path
from scapy.all import (Ether, IP, TCP, UDP, DNS, DNSQR, DNSRR, Raw, wrpcap)
import time, struct, random

OUT = Path(__file__).resolve().parent / "lab-beacon.pcap"
pkts = []
t0 = time.time() - 3600  # one hour of history

def add(p, dt):
    p.time = t0 + dt
    pkts.append(p)

# --- Normal branch traffic (RFC5737 / RFC1918) ---
client = "198.51.100.40"
gw = "198.51.100.1"
dns = "198.51.100.53"
web = "203.0.113.10"       # TEST-NET-3
mail = "198.51.100.25"     # TEST-NET-2
c2 = "203.0.113.77"        # fake C2 in TEST-NET-3
tunnel_ns = "198.51.100.53"

# DNS A lookups for legitimate-looking hosts
for i, name in enumerate(["ntp.lab.example", "update.acme.example", "mail.acme.example", "cdn.acme.example"]):
    q = Ether()/IP(src=client, dst=dns)/UDP(sport=53000+i, dport=53)/DNS(rd=1, qd=DNSQR(qname=name))
    add(q, 5+i)
    a = Ether()/IP(src=dns, dst=client)/UDP(sport=53, dport=53000+i)/DNS(
        id=q[DNS].id, qr=1, aa=1, rd=1, ra=1, qd=q[DNS].qd,
        an=DNSRR(rrname=name, ttl=60, rdata=web if "cdn" not in name else "203.0.113.11"))
    add(a, 5.05+i)

# Short HTTP GET to web
sport=40000
syn = Ether()/IP(src=client,dst=web)/TCP(sport=sport,dport=80,flags="S",seq=1000)
add(syn, 20)
synack = Ether()/IP(src=web,dst=client)/TCP(sport=80,dport=sport,flags="SA",seq=2000,ack=1001)
add(synack, 20.01)
ack = Ether()/IP(src=client,dst=web)/TCP(sport=sport,dport=80,flags="A",seq=1001,ack=2001)
add(ack, 20.02)
get = Ether()/IP(src=client,dst=web)/TCP(sport=sport,dport=80,flags="PA",seq=1001,ack=2001)/Raw(b"GET /health HTTP/1.1\r\nHost: update.acme.example\r\n\r\n")
add(get, 20.03)
resp = Ether()/IP(src=web,dst=client)/TCP(sport=80,dport=sport,flags="PA",seq=2001,ack=1001+len(get[Raw]))/Raw(b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nok")
add(resp, 20.04)

# --- Periodic C2-like beacon every 60s on TCP/4444 (classic meterpreter-ish port) ---
# Small outbound, tiny inbound ACK = asymmetric / beacon pattern
bsport = 51000
for n in range(12):
    dt = 120 + n*60
    seq = 5000 + n*100
    # SYN + data blob + FIN-ish keepalive pattern simplified as PSH/ACK both ways
    out = Ether()/IP(src=client,dst=c2)/TCP(sport=bsport,dport=4444,flags="PA",seq=seq,ack=1)/Raw(bytes([n & 0xff])*48)
    add(out, dt)
    ack = Ether()/IP(src=c2,dst=client)/TCP(sport=4444,dport=bsport,flags="A",seq=1,ack=seq+48)/Raw(b"\x00\x01")
    add(ack, dt+0.2)

# --- DNS tunneling-like queries: long label to attacker-controlled name ---
for n in range(8):
    label = ("a"*40 + f"{n:02x}")[:63]
    qname = f"{label}.data.evil-lab.example"
    q = Ether()/IP(src=client,dst=dns)/UDP(sport=54000+n,dport=53)/DNS(rd=1,qd=DNSQR(qname=qname,qtype="TXT"))
    add(q, 200+n*15)
    # NXDOMAIN-ish empty answer keeps it suspicious without real resolution
    a = Ether()/IP(src=dns,dst=client)/UDP(sport=53,dport=54000+n)/DNS(id=q[DNS].id,qr=1,rd=1,ra=1,rcode=3,qd=q[DNS].qd)
    add(a, 200.05+n*15)

# One more TLS ClientHello-ish blob to C2 on 443 for JA3 opportunity (raw bytes, not full handshake)
tls = Ether()/IP(src=client,dst=c2)/TCP(sport=52000,dport=443,flags="PA",seq=1,ack=1)/Raw(
    b"\x16\x03\x01\x00\x2e\x01\x00\x00\x2a\x03\x03" + b"\x11"*32 + b"\x00\x00\x02\x00\x2f\x01\x00")
add(tls, 900)

wrpcap(str(OUT), pkts)
print(f"Wrote {OUT} packets={len(pkts)}")
