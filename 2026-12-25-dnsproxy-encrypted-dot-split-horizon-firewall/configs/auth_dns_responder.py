#!/usr/bin/env python3
"""Minimal deterministic authoritative UDP/5353 DNS responder for lab zones."""
import socket, struct, sys

RECORDS = {}
for arg in sys.argv[1:]:
    name, ip = arg.split("=", 1)
    RECORDS[name.lower().rstrip(".")] = ip

def parse_qname(data, offset=12):
    labels = []
    while True:
        ln = data[offset]
        if ln == 0:
            offset += 1
            break
        labels.append(data[offset + 1:offset + 1 + ln].decode("ascii", errors="ignore"))
        offset += 1 + ln
    qtype, qclass = struct.unpack("!HH", data[offset:offset + 4])
    return ".".join(labels).lower(), qtype, qclass, offset + 4

def build_reply(req):
    txid, flags = struct.unpack("!HH", req[:4])
    qname, qtype, qclass, qend = parse_qname(req)
    question = req[12:qend]
    ip = RECORDS.get(qname)
    if ip and qtype == 1:
        hdr = struct.pack("!HHHHHH", txid, 0x8580, 1, 1, 0, 0)
        ans = struct.pack("!HHHIH", 0xC00C, 1, 1, 120, 4) + socket.inet_aton(ip)
        return hdr + question + ans
    # NXDOMAIN
    hdr = struct.pack("!HHHHHH", txid, 0x8583, 1, 0, 0, 0)
    return hdr + question

def main():
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("127.0.0.1", 5353))
    while True:
        data, addr = sock.recvfrom(512)
        try:
            sock.sendto(build_reply(data), addr)
        except Exception:
            pass

if __name__ == "__main__":
    main()
