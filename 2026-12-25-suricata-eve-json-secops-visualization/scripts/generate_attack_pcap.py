"""Write a local Ethernet capture. No sockets are opened."""
import os
import socket
import struct
import time

pack = struct.pack
clients = ["198.51.100.23", "203.0.113.44", "203.0.113.88",
           "192.0.2.77", "198.51.100.91"]
web, resolver = "10.20.30.10", "10.20.30.53"
mac_a, mac_b = bytes.fromhex("020000000001"), bytes.fromhex("020000000002")
frames = []


def checksum(data):
    data += bytes(len(data) % 2)
    total = sum(struct.unpack("!%dH" % (len(data) // 2), data))
    while total >> 16:
        total = (total & 65535) + (total >> 16)
    return 65535 - total


def packet(src, dst, sport, dport, flags=0, seq=0, ack=0, data=b""):
    proto = 6 if flags else 17
    pair = socket.inet_aton(src) + socket.inet_aton(dst)
    if flags:
        header = pack("!HHIIBBHHH", sport, dport, seq, ack, 80, flags, 32768, 0, 0)
        offset = 16
    else:
        header = pack("!HHHH", sport, dport, 8 + len(data), 0)
        offset = 6
    segment = header + data
    pseudo = pair + pack("!BBH", 0, proto, len(segment))
    check = checksum(pseudo + segment) or 65535
    segment = segment[:offset] + pack("!H", check) + segment[offset + 2:]
    ip = pack("!BBHHHBBH", 69, 0, 20 + len(segment), len(frames), 16384, 64, proto, 0) + pair
    ip = ip[:10] + pack("!H", checksum(ip)) + pair
    eth = (mac_b + mac_a if src in clients else mac_a + mac_b) + b"\x08\x00"
    frames.append((eth + ip + segment).ljust(60, bytes(1)))


def exchange(client, port, request, response):
    sport = 32000 + len(frames)
    a, b = 10 * sport, 20 * sport
    forward = client, web, sport, port
    reverse = web, client, port, sport
    packet(*forward, 2, a)
    packet(*reverse, 18, b, a + 1)
    a, b = a + 1, b + 1
    packet(*forward, 16, a, b)
    packet(*forward, 24, a, b, request)
    a += len(request)
    packet(*reverse, 24, b, a, response)
    b += len(response)
    packet(*forward, 17, a, b)
    packet(*reverse, 17, b, a + 1)
    packet(*forward, 16, a + 1, b + 1)


def http(client, path, agent="Mozilla/5.0"):
    request = (f"GET {path} HTTP/1.1\r\nHost: portal.example\r\n"
               f"User-Agent: {agent}\r\nConnection: close\r\n\r\n")
    exchange(client, 80, request.encode(), b"HTTP/1.1 204 No Content\r\nConnection: close\r\n\r\n")


def dns(client, name):
    tx = len(frames)
    labels = b"".join(bytes([len(s)]) + s.encode() for s in name.split("."))
    question = labels + bytes(1) + pack("!HH", 1, 1)
    query = pack("!6H", tx, 256, 1, 0, 0, 0) + question
    answer = pack("!6H", tx, 0x8180, 1, 1, 0, 0) + question
    answer += pack("!HHHIH", 0xc00c, 1, 1, 60, 4) + socket.inet_aton(web)
    packet(client, resolver, 49000 + tx, 53, data=query)
    packet(resolver, client, 53, 49000 + tx, data=answer)


def vector(data):
    return pack("!H", len(data)) + data


def hello(kind, body):
    handshake = bytes([kind]) + len(body).to_bytes(3, "big") + body
    return bytes.fromhex("160303") + vector(handshake)


def tls(client, name):
    sni = bytes(2) + vector(vector(bytes(1) + vector(name.encode())))
    # TLS 1.3 hello pair with synthetic key share bytes. No encrypted payload.
    version = bytes.fromhex("0303")
    extensions = sni + bytes.fromhex("002b0003020304 000a00040002001d 000d000400020804")
    share = bytes.fromhex("001d0020") + os.urandom(32)
    extensions += bytes.fromhex("0033") + vector(vector(share))
    ch = version + os.urandom(32) + bytes.fromhex("00 00021301 0100") + vector(extensions)
    ext = bytes.fromhex("002b00020304 00330024001d0020") + os.urandom(32)
    sh = version + os.urandom(32) + bytes.fromhex("00 1301 00") + vector(ext)
    exchange(client, 443, hello(1, ch), hello(2, sh))


def build():
    start = time.time() - 599
    stamps = []
    for i in range(20):
        client = clients[i % 5]
        http(client, "/search?q=UNION%20SELECT%201")
        if i % 3:
            dns(client, "node.callback.invalid")
        if i % 2:
            http(client, "/status", "LabBeacon/1.0")
        if i % 4 == 0:
            tls(client, "edge.relay.invalid")
        dns(client, "portal.example")
        http(client, "/index.html")
        tls(client, "portal.example")
        if i % 3 == 0:
            for port in range(8000, 8012):
                packet(client, web, 40000 + len(frames), port, 2, 100 + port)
        stamps.extend(start + 31 * i + j * 0.008 for j in range(len(frames) - len(stamps)))
    folder = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "pcaps")
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, "attack_lab.pcap"), "wb") as out:
        out.write(pack("<IHHIIII", 0xa1b2c3d4, 2, 4, 0, 0, 65535, 1))
        for stamp, frame in zip(stamps, frames):
            sec, us = divmod(int(stamp * 1000000), 1000000)
            out.write(pack("<IIII", sec, us, len(frame), len(frame)) + frame)
    print(f"pcaps/attack_lab.pcap written with {len(frames)} packets")


if __name__ == "__main__":
    build()
