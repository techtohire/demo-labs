#!/usr/bin/env python3
"""Generate realistic multi-stage attack + benign PCAP for Suricata 7 IDS lab."""
import os
import struct
import time
from scapy.all import Ether, IP, TCP, UDP, DNS, DNSQR, Raw, wrpcap

OUT_PCAP = "/lab/pcaps/attack_replay.pcap"
os.makedirs(os.path.dirname(OUT_PCAP), exist_ok=True)

pkts = []
base_ts = 1766678400.0  # Fixed deterministic epoch for clean replay

def add_pkt(p, dt=0.05):
    global base_ts
    base_ts += dt
    p.time = base_ts
    pkts.append(p)

def tcp_session(src_ip, dst_ip, sport, dport, client_payload, server_payload=b""):
    seq_c = 1000
    seq_s = 5000
    # 3-way handshake
    add_pkt(Ether()/IP(src=src_ip, dst=dst_ip)/TCP(sport=sport, dport=dport, flags="S", seq=seq_c), 0.02)
    add_pkt(Ether()/IP(src=dst_ip, dst=src_ip)/TCP(sport=dport, dport=sport, flags="SA", seq=seq_s, ack=seq_c+1), 0.02)
    add_pkt(Ether()/IP(src=src_ip, dst=dst_ip)/TCP(sport=sport, dport=dport, flags="A", seq=seq_c+1, ack=seq_s+1), 0.02)
    seq_c += 1
    seq_s += 1
    # Client payload
    if client_payload:
        add_pkt(Ether()/IP(src=src_ip, dst=dst_ip)/TCP(sport=sport, dport=dport, flags="PA", seq=seq_c, ack=seq_s)/Raw(load=client_payload), 0.05)
        seq_c += len(client_payload)
        add_pkt(Ether()/IP(src=dst_ip, dst=src_ip)/TCP(sport=dport, dport=sport, flags="A", seq=seq_s, ack=seq_c), 0.02)
    # Server payload
    if server_payload:
        add_pkt(Ether()/IP(src=dst_ip, dst=src_ip)/TCP(sport=dport, dport=sport, flags="PA", seq=seq_s, ack=seq_c)/Raw(load=server_payload), 0.05)
        seq_s += len(server_payload)
        add_pkt(Ether()/IP(src=src_ip, dst=dst_ip)/TCP(sport=sport, dport=dport, flags="A", seq=seq_c, ack=seq_s), 0.02)
    # Teardown
    add_pkt(Ether()/IP(src=src_ip, dst=dst_ip)/TCP(sport=sport, dport=dport, flags="FA", seq=seq_c, ack=seq_s), 0.02)
    add_pkt(Ether()/IP(src=dst_ip, dst=src_ip)/TCP(sport=dport, dport=sport, flags="FA", seq=seq_s, ack=seq_c+1), 0.02)

def build_tls_client_hello(sni_host: str) -> bytes:
    sni_bytes = sni_host.encode("ascii")
    # Server Name Indication extension (type 0x0000)
    sni_entry = b"\x00" + struct.pack("!H", len(sni_bytes)) + sni_bytes
    sni_list = struct.pack("!H", len(sni_entry)) + sni_entry
    ext_sni = struct.pack("!HH", 0x0000, len(sni_list)) + sni_list
    extensions = struct.pack("!H", len(ext_sni)) + ext_sni

    version = b"\x03\x03"  # TLS 1.2
    random_bytes = b"\x42" * 32
    session_id = b"\x00"
    cipher_suites = struct.pack("!H", 4) + b"\xc0\x2f\x00\x9c"
    compression = b"\x01\x00"

    body = version + random_bytes + session_id + cipher_suites + compression + extensions
    handshake = b"\x01" + struct.pack("!I", len(body))[1:] + body
    record = b"\x16\x03\x01" + struct.pack("!H", len(handshake)) + handshake
    return record

# 1. Benign HTTP traffic (baseline)
tcp_session(
    "10.20.30.100", "10.20.30.10", 51001, 80,
    b"GET /index.html HTTP/1.1\r\nHost: app.corp.example\r\nUser-Agent: Mozilla/5.0\r\n\r\n",
    b"HTTP/1.1 200 OK\r\nContent-Length: 13\r\n\r\nHello, World!"
)

# 2. HTTP SQL Injection (2 attempts from external attacker 198.51.100.44)
for idx, uri in enumerate([
    "/api/v1/products?id=1%20UNION%20SELECT%20username,password%20FROM%20users--",
    "/api/v1/orders?ref=99+UNION+SELECT+credit_card,cvv+FROM+payments--",
]):
    req = f"GET {uri} HTTP/1.1\r\nHost: app.corp.example\r\nUser-Agent: sqlmap/1.8\r\n\r\n".encode()
    resp = b"HTTP/1.1 500 Internal Server Error\r\nContent-Length: 18\r\n\r\nSQL syntax failure"
    tcp_session("198.51.100.44", "10.20.30.10", 52010 + idx, 80, req, resp)

# 3. DNS Tunneling / Exfiltration (4 high-entropy hex queries from compromised host 10.20.30.55)
hex_chunks = [
    "a7f9c2e14b8d03f6a91c4e2b8d7a6f5e.exfil.malicious-c2.example",
    "b3e8d1a4c9f20765e1a4b8c3d7f2901a.exfil.malicious-c2.example",
    "c5d0f8e2a1b49376f0e2c4a8b1d5e93f.exfil.malicious-c2.example",
    "d9a4b7c1e5f80234a6b9c2d5e8f1047b.exfil.malicious-c2.example",
]
for i, qname in enumerate(hex_chunks):
    add_pkt(
        Ether()/IP(src="10.20.30.55", dst="10.20.30.2")/UDP(sport=53000+i, dport=53)/DNS(rd=1, qd=DNSQR(qname=qname, qtype="TXT")),
        0.35
    )

# 4. SSH Brute-Force / Rapid Connection Spray from 203.0.113.77 -> 10.20.30.20:22
for attempt in range(8):
    tcp_session(
        "203.0.113.77", "10.20.30.20", 54000 + attempt, 22,
        b"SSH-2.0-OpenSSH_8.9p1\r\n",
        b"SSH-2.0-OpenSSH_9.6p1 Ubuntu-3ubuntu13\r\n"
    )

# 5. Suspicious TLS SNI C2 Beacon from 10.20.30.55 -> 198.51.100.88:443
for b_idx in range(2):
    ch = build_tls_client_hello("sync-update.cobalt-beacon.example")
    tcp_session("10.20.30.55", "198.51.100.88", 55100 + b_idx, 443, ch)

# 6. Noisy internal synthetic health monitor (false-positive tuning demo)
for h_idx in range(6):
    req = f"GET /healthz?check=select&seq={h_idx} HTTP/1.1\r\nHost: app.corp.example\r\nUser-Agent: UptimeProbe/2.1\r\n\r\n".encode()
    resp = b"HTTP/1.1 200 OK\r\nContent-Length: 2\r\n\r\nOK"
    tcp_session("10.20.30.250", "10.20.30.10", 56000 + h_idx, 80, req, resp)

wrpcap(OUT_PCAP, pkts)
print(f"Wrote {len(pkts)} packets to {OUT_PCAP} ({os.path.getsize(OUT_PCAP)} bytes)")
