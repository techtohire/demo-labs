#!/usr/bin/env python3
"""Generate a safe, self-contained RFC 5737 synthetic lab PCAP for the Arkime Web GUI demo.

All IP addresses belong strictly to RFC 5737 documentation blocks:
  - 192.0.2.0/24   (TEST-NET-1: lab workstations)
  - 198.51.100.0/24 (TEST-NET-2: lab DNS and web servers)
  - 203.0.113.0/24 (TEST-NET-3: lab API and management hosts)

No real IPs, no secrets, no external traffic.
"""
import os
import socket
import struct
import time
from pathlib import Path


def ip_checksum(data: bytes) -> int:
    if len(data) % 2:
        data += b"\x00"
    s = sum(struct.unpack(f"!{len(data)//2}H", data))
    s = (s >> 16) + (s & 0xFFFF)
    s += s >> 16
    return (~s) & 0xFFFF


def l4_checksum(src_ip: bytes, dst_ip: bytes, proto: int, payload: bytes) -> int:
    pseudo = src_ip + dst_ip + struct.pack("!BBH", 0, proto, len(payload))
    return ip_checksum(pseudo + payload)


def eth_frame(src_mac: bytes, dst_mac: bytes, ethertype: int, payload: bytes) -> bytes:
    return dst_mac + src_mac + struct.pack("!H", ethertype) + payload


def ipv4_packet(src: str, dst: str, proto: int, payload: bytes, ip_id: int = 1) -> bytes:
    src_b = socket.inet_aton(src)
    dst_b = socket.inet_aton(dst)
    ver_ihl = 0x45
    tos = 0
    total_len = 20 + len(payload)
    flags_frag = 0x4000  # DF
    ttl = 64
    hdr = struct.pack("!BBHHHBBH4s4s", ver_ihl, tos, total_len, ip_id & 0xFFFF, flags_frag, ttl, proto, 0, src_b, dst_b)
    chk = ip_checksum(hdr)
    hdr = struct.pack("!BBHHHBBH4s4s", ver_ihl, tos, total_len, ip_id & 0xFFFF, flags_frag, ttl, proto, chk, src_b, dst_b)
    return hdr + payload


def udp_segment(src: str, dst: str, sport: int, dport: int, payload: bytes) -> bytes:
    length = 8 + len(payload)
    hdr = struct.pack("!HHHH", sport, dport, length, 0)
    chk = l4_checksum(socket.inet_aton(src), socket.inet_aton(dst), 17, hdr + payload)
    if chk == 0:
        chk = 0xFFFF
    return struct.pack("!HHHH", sport, dport, length, chk) + payload


def tcp_segment(src: str, dst: str, sport: int, dport: int, seq: int, ack: int, flags: int, payload: bytes = b"") -> bytes:
    data_offset = (5 << 4)
    window = 65535
    hdr = struct.pack("!HHLLBBHHH", sport, dport, seq & 0xFFFFFFFF, ack & 0xFFFFFFFF, data_offset, flags, window, 0, 0)
    chk = l4_checksum(socket.inet_aton(src), socket.inet_aton(dst), 6, hdr + payload)
    hdr = struct.pack("!HHLLBBHHH", sport, dport, seq & 0xFFFFFFFF, ack & 0xFFFFFFFF, data_offset, flags, window, chk, 0)
    return hdr + payload


def icmp_echo(icmp_type: int, ident: int, seq: int, payload: bytes) -> bytes:
    hdr = struct.pack("!BBHHH", icmp_type, 0, 0, ident, seq)
    chk = ip_checksum(hdr + payload)
    return struct.pack("!BBHHH", icmp_type, 0, chk, ident, seq) + payload


def dns_encode_name(name: str) -> bytes:
    out = b""
    for part in name.rstrip(".").split("."):
        b = part.encode("ascii")
        out += bytes([len(b)]) + b
    return out + b"\x00"


def dns_query_pkt(txid: int, qname: str) -> bytes:
    hdr = struct.pack("!HHHHHH", txid, 0x0100, 1, 0, 0, 0)
    q = dns_encode_name(qname) + struct.pack("!HH", 1, 1)  # A, IN
    return hdr + q


def dns_response_pkt(txid: int, qname: str, answer_ip: str) -> bytes:
    hdr = struct.pack("!HHHHHH", txid, 0x8180, 1, 1, 0, 0)
    q = dns_encode_name(qname) + struct.pack("!HH", 1, 1)
    ans = b"\xc0\x0c" + struct.pack("!HHIH", 1, 1, 300, 4) + socket.inet_aton(answer_ip)
    return hdr + q + ans


MACS = {
    "192.0.2.10": b"\x02\x00\x00\x00\x02\x10",
    "192.0.2.20": b"\x02\x00\x00\x00\x02\x20",
    "198.51.100.53": b"\x02\x00\x00\x64\x00\x53",
    "198.51.100.80": b"\x02\x00\x00\x64\x00\x80",
    "203.0.113.10": b"\x02\x00\x00\x71\x00\x10",
    "203.0.113.25": b"\x02\x00\x00\x71\x00\x25",
}


class PcapBuilder:
    def __init__(self, base_ts: float):
        self.base_ts = base_ts
        self.packets: list[tuple[float, bytes]] = []
        self.ip_id = 1000

    def add_ip(self, ts: float, src: str, dst: str, proto: int, l4: bytes):
        self.ip_id += 1
        ip = ipv4_packet(src, dst, proto, l4, self.ip_id)
        frame = eth_frame(MACS[src], MACS[dst], 0x0800, ip)
        self.packets.append((ts, frame))

    def add_dns(self, ts: float, client: str, server: str, sport: int, txid: int, qname: str, answer_ip: str):
        q = dns_query_pkt(txid, qname)
        r = dns_response_pkt(txid, qname, answer_ip)
        self.add_ip(ts, client, server, 17, udp_segment(client, server, sport, 53, q))
        self.add_ip(ts + 0.012, server, client, 17, udp_segment(server, client, 53, sport, r))

    def add_tcp_exchange(self, ts: float, client: str, server: str, sport: int, dport: int, req: bytes, resp: bytes):
        c_seq = 100000 + (sport * 13)
        s_seq = 500000 + (dport * 17)
        SYN, ACK, PSH, FIN = 0x02, 0x10, 0x08, 0x01
        self.add_ip(ts, client, server, 6, tcp_segment(client, server, sport, dport, c_seq, 0, SYN))
        self.add_ip(ts + 0.008, server, client, 6, tcp_segment(server, client, dport, sport, s_seq, c_seq + 1, SYN | ACK))
        c_seq += 1
        s_seq += 1
        self.add_ip(ts + 0.014, client, server, 6, tcp_segment(client, server, sport, dport, c_seq, s_seq, ACK))
        if req:
            self.add_ip(ts + 0.022, client, server, 6, tcp_segment(client, server, sport, dport, c_seq, s_seq, PSH | ACK, req))
            c_seq += len(req)
            self.add_ip(ts + 0.030, server, client, 6, tcp_segment(server, client, dport, sport, s_seq, c_seq, ACK))
        if resp:
            self.add_ip(ts + 0.048, server, client, 6, tcp_segment(server, client, dport, sport, s_seq, c_seq, PSH | ACK, resp))
            s_seq += len(resp)
            self.add_ip(ts + 0.056, client, server, 6, tcp_segment(client, server, sport, dport, c_seq, s_seq, ACK))
        self.add_ip(ts + 0.070, client, server, 6, tcp_segment(client, server, sport, dport, c_seq, s_seq, FIN | ACK))
        c_seq += 1
        self.add_ip(ts + 0.078, server, client, 6, tcp_segment(server, client, dport, sport, s_seq, c_seq, FIN | ACK))
        s_seq += 1
        self.add_ip(ts + 0.084, client, server, 6, tcp_segment(client, server, sport, dport, c_seq, s_seq, ACK))

    def add_tcp_refused(self, ts: float, client: str, server: str, sport: int, dport: int):
        c_seq = 200000 + sport
        SYN, RST, ACK = 0x02, 0x04, 0x10
        self.add_ip(ts, client, server, 6, tcp_segment(client, server, sport, dport, c_seq, 0, SYN))
        self.add_ip(ts + 0.005, server, client, 6, tcp_segment(server, client, dport, sport, 0, c_seq + 1, RST | ACK))

    def add_icmp_ping(self, ts: float, client: str, server: str, ident: int, count: int = 4):
        for i in range(1, count + 1):
            t = ts + (i - 1) * 1.0
            payload = f"arkime-lab-ping-seq-{i:02d}".encode("ascii")
            self.add_ip(t, client, server, 1, icmp_echo(8, ident, i, payload))
            self.add_ip(t + 0.009, server, client, 1, icmp_echo(0, ident, i, payload))

    def write(self, path: Path):
        self.packets.sort(key=lambda x: x[0])
        with path.open("wb") as f:
            # Global PCAP header (little-endian, Ethernet linktype 1)
            f.write(struct.pack("<IHHiIII", 0xA1B2C3D4, 2, 4, 0, 0, 65535, 1))
            for ts, frame in self.packets:
                sec = int(ts)
                usec = int((ts - sec) * 1_000_000)
                f.write(struct.pack("<IIII", sec, usec, len(frame), len(frame)))
                f.write(frame)


def build_lab_pcap(out_path: Path):
    # Anchor timestamps to ~30 minutes before current UTC time so Arkime default "Last Hour" / "Last 24 Hours" shows them cleanly
    now = time.time()
    t0 = now - 1500  # 25 minutes ago
    b = PcapBuilder(t0)

    # 1. DNS lookups across the 20-minute window
    dns_cases = [
        (0, "192.0.2.10", 51001, 0x1001, "web-01.lab.internal", "198.51.100.80"),
        (45, "192.0.2.10", 51002, 0x1002, "api-01.lab.internal", "203.0.113.25"),
        (120, "192.0.2.20", 51003, 0x1003, "web-01.lab.internal", "198.51.100.80"),
        (240, "192.0.2.20", 51004, 0x1004, "mgmt-01.lab.internal", "203.0.113.10"),
        (420, "192.0.2.10", 51005, 0x1005, "status.lab.internal", "198.51.100.80"),
        (660, "192.0.2.20", 51006, 0x1006, "api-01.lab.internal", "203.0.113.25"),
        (900, "192.0.2.10", 51007, 0x1007, "portal.lab.internal", "198.51.100.80"),
        (1140, "192.0.2.20", 51008, 0x1008, "metrics.lab.internal", "203.0.113.25"),
    ]
    for offset, client, sport, txid, qname, ans in dns_cases:
        b.add_dns(t0 + offset, client, "198.51.100.53", sport, txid, qname, ans)

    # 2. HTTP sessions (clear, readable headers and bodies for Packet Bytes inspection)
    http_req_1 = (
        b"GET /health HTTP/1.1\r\n"
        b"Host: web-01.lab.internal\r\n"
        b"User-Agent: NetOpsCheck/1.0\r\n"
        b"Accept: application/json\r\n"
        b"Connection: close\r\n\r\n"
    )
    http_resp_1 = (
        b"HTTP/1.1 200 OK\r\n"
        b"Content-Type: application/json\r\n"
        b"Server: LabHTTP/1.0\r\n"
        b"Content-Length: 55\r\n"
        b"Connection: close\r\n\r\n"
        b'{"service":"web-01","status":"healthy","uptime_s":4812}'
    )
    b.add_tcp_exchange(t0 + 15, "192.0.2.10", "198.51.100.80", 52001, 80, http_req_1, http_resp_1)

    http_req_2 = (
        b"GET /api/v1/interfaces HTTP/1.1\r\n"
        b"Host: api-01.lab.internal:8080\r\n"
        b"User-Agent: NetOpsPoller/2.1\r\n"
        b"Accept: application/json\r\n"
        b"Connection: close\r\n\r\n"
    )
    http_resp_2 = (
        b"HTTP/1.1 200 OK\r\n"
        b"Content-Type: application/json\r\n"
        b"Server: LabAPI/2.1\r\n"
        b"Content-Length: 92\r\n"
        b"Connection: close\r\n\r\n"
        b'{"device":"rtr-core-01","interfaces":[{"name":"eth0","state":"up"},{"name":"eth1","state":"up"}]}'
    )
    b.add_tcp_exchange(t0 + 90, "192.0.2.10", "203.0.113.25", 52002, 8080, http_req_2, http_resp_2)

    http_req_3 = (
        b"GET /reports/daily.txt HTTP/1.1\r\n"
        b"Host: web-01.lab.internal\r\n"
        b"User-Agent: curl/8.5.0\r\n"
        b"Accept: text/plain\r\n"
        b"Connection: close\r\n\r\n"
    )
    http_resp_3 = (
        b"HTTP/1.1 200 OK\r\n"
        b"Content-Type: text/plain\r\n"
        b"Server: LabHTTP/1.0\r\n"
        b"Content-Length: 74\r\n"
        b"Connection: close\r\n\r\n"
        b"Lab Daily Link Check: core-sw01 OK, edge-rtr01 OK, packet loss 0.0 percent"
    )
    b.add_tcp_exchange(t0 + 180, "192.0.2.20", "198.51.100.80", 52003, 80, http_req_3, http_resp_3)

    http_req_4 = (
        b"GET /admin/missing HTTP/1.1\r\n"
        b"Host: web-01.lab.internal\r\n"
        b"User-Agent: NetOpsAudit/1.0\r\n"
        b"Accept: */*\r\n"
        b"Connection: close\r\n\r\n"
    )
    http_resp_4 = (
        b"HTTP/1.1 404 Not Found\r\n"
        b"Content-Type: text/plain\r\n"
        b"Server: LabHTTP/1.0\r\n"
        b"Content-Length: 29\r\n"
        b"Connection: close\r\n\r\n"
        b"Resource not found on web-01."
    )
    b.add_tcp_exchange(t0 + 360, "192.0.2.20", "198.51.100.80", 52004, 80, http_req_4, http_resp_4)

    http_req_5 = (
        b"POST /api/v1/check HTTP/1.1\r\n"
        b"Host: api-01.lab.internal:8080\r\n"
        b"User-Agent: NetOpsPoller/2.1\r\n"
        b"Content-Type: application/json\r\n"
        b"Content-Length: 38\r\n"
        b"Connection: close\r\n\r\n"
        b'{"target":"198.51.100.80","port":80}'
    )
    http_resp_5 = (
        b"HTTP/1.1 200 OK\r\n"
        b"Content-Type: application/json\r\n"
        b"Server: LabAPI/2.1\r\n"
        b"Content-Length: 42\r\n"
        b"Connection: close\r\n\r\n"
        b'{"reachable":true,"rtt_ms":1.4,"code":200}'
    )
    b.add_tcp_exchange(t0 + 720, "192.0.2.20", "203.0.113.25", 52005, 8080, http_req_5, http_resp_5)

    http_req_6 = (
        b"GET /status HTTP/1.1\r\n"
        b"Host: portal.lab.internal\r\n"
        b"User-Agent: NetOpsBrowser/1.0\r\n"
        b"Accept: text/html\r\n"
        b"Connection: close\r\n\r\n"
    )
    http_resp_6 = (
        b"HTTP/1.1 200 OK\r\n"
        b"Content-Type: text/html\r\n"
        b"Server: LabHTTP/1.0\r\n"
        b"Content-Length: 56\r\n"
        b"Connection: close\r\n\r\n"
        b"<html><body><h1>Lab Portal OK</h1></body></html>\n"
    )
    b.add_tcp_exchange(t0 + 960, "192.0.2.10", "198.51.100.80", 52006, 80, http_req_6, http_resp_6)

    # 3. SSH banner exchange on port 22
    b.add_tcp_exchange(
        t0 + 300,
        "192.0.2.10",
        "203.0.113.10",
        53001,
        22,
        b"SSH-2.0-OpenSSH_9.6p1 Ubuntu-3ubuntu13\r\n",
        b"SSH-2.0-OpenSSH_9.6p1 LabMgmt\r\n",
    )
    b.add_tcp_exchange(
        t0 + 840,
        "192.0.2.20",
        "203.0.113.10",
        53002,
        22,
        b"SSH-2.0-OpenSSH_9.6p1 Ubuntu-3ubuntu13\r\n",
        b"SSH-2.0-OpenSSH_9.6p1 LabMgmt\r\n",
    )

    # 4. ICMP pings
    b.add_icmp_ping(t0 + 500, "192.0.2.10", "203.0.113.10", 0x4201, count=4)
    b.add_icmp_ping(t0 + 1020, "192.0.2.20", "198.51.100.80", 0x4202, count=4)

    # 5. TCP connection refused (SYN -> RST/ACK) on closed port 8443
    b.add_tcp_refused(t0 + 600, "192.0.2.10", "203.0.113.10", 54001, 8443)
    b.add_tcp_refused(t0 + 1200, "192.0.2.20", "203.0.113.10", 54002, 8443)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    b.write(out_path)
    print(f"Wrote {len(b.packets)} packets to {out_path} ({out_path.stat().st_size} bytes)")


if __name__ == "__main__":
    default_out = Path(__file__).resolve().parent / "pcap" / "lab-sample.pcap"
    build_lab_pcap(default_out)
