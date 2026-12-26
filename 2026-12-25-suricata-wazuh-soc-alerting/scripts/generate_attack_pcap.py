"""Write offline Ethernet captures only. No network sockets or external dependencies."""
from pathlib import Path
from ipaddress import IPv4Address
from struct import pack, unpack
import ssl
import time

OUT = Path(__file__).resolve().parents[1] / 'pcaps'
OUT.mkdir(exist_ok=True)
SOURCES = ['198.51.100.23', '203.0.113.44', '203.0.113.88', '192.0.2.77', '198.51.100.91']


def checksum(data):
    data += b'\0' * (len(data) % 2)
    total = sum(unpack(f'!{len(data)//2}H', data))
    while total >> 16:
        total = (total & 65535) + (total >> 16)
    return total ^ 65535


def tls_exchange():
    # Use in-memory TLS so the capture never connects to any machine.
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    ctx.maximum_version = ssl.TLSVersion.TLSv1_2
    ci, co, si, so = [ssl.MemoryBIO() for _ in range(4)]
    client = ctx.wrap_bio(ci, co, server_hostname='suspicious.test')
    certs = OUT.parent / 'certs'
    server_ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    if (certs / 'suspicious.test.pem').exists():
        server_ctx.load_cert_chain(certs / 'suspicious.test.pem', certs / 'suspicious.test-key.pem')
        server = server_ctx.wrap_bio(si, so, server_side=True)
    else:
        server = None
    chunks = []
    for peer, output, target in [(client, co, si), (server, so, ci)] * 2:
        if peer is None:
            break  # ClientHello alone still triggers the SNI signature.
        try:
            peer.do_handshake()
        except ssl.SSLWantReadError:
            pass
        chunks.append(output.read())
        target.write(chunks[-1])
    return chunks


class Capture:
    def __init__(self, file):
        self.file = file
        self.number = 0
        self.start = int((time.time() - 1) * 1000000)
        file.write(pack('<IHHIIII', 0xa1b2c3d4, 2, 4, 0, 0, 65535, 1))

    def frame(self, src, dst, proto, header, payload=b'', reverse=False):
        self.number += 1
        pair = IPv4Address(src).packed + IPv4Address(dst).packed
        size = len(header) + len(payload)
        check = checksum(pair + pack('!BBH', 0, proto, size) + header + payload)
        off = 16 if proto == 6 else 6
        segment = header[:off] + pack('!H', check or 65535) + header[off+2:] + payload
        ip = pack('!BBHHHBBH', 69, 0, 20+size, self.number, 16384, 64, proto, 0) + pair
        mac = bytes.fromhex('020000000002020000000001')
        if reverse:
            mac = mac[6:] + mac[:6]
        packet = mac + b'\x08\x00' + ip[:10] + pack('!H', checksum(ip)) + pair + segment
        packet = packet.ljust(60, b'\0')
        ts = divmod(self.start + 3000*self.number, 1000000)
        self.file.write(pack('<IIII', *ts, len(packet), len(packet)) + packet)

    def tcp(self, who, port, payload=None):
        src, dst = SOURCES[who], '10.20.30.10'
        sport = 41000 + self.number
        def send(flags, seq, ack, body=b'', rev=False):
            ports = (port, sport) if rev else (sport, port)
            header = pack('!HHIIBBHHH', *ports, seq, ack, 80, flags, 32768, 0, 0)
            self.frame(dst if rev else src, src if rev else dst, 6, header, body, rev)
        send(2, 100, 0)
        if payload is None:  # Unanswered SYNs in the scan fixture
            return
        send(18, 900, 101, rev=True)
        send(16, 101, 901)
        c, r = 101, 901
        for i, chunk in enumerate(payload if isinstance(payload, list) else [payload]):
            for offset in range(0, len(chunk), 1400):
                part = chunk[offset:offset+1400]
                if i % 2:
                    send(24, r, c, part, True)
                    r += len(part)
                else:
                    send(24, c, r, part)
                    c += len(part)
        send(16, r, c, rev=True)
        send(17, c, r)
        send(17, r, c+1, rev=True)
        send(16, c+1, r+1)

    def dns(self):
        question = b'\x0abad-domain\x04test\0\0\1\0\1'
        data = pack('!6H', self.number, 256, 1, 0, 0, 0) + question
        self.frame(SOURCES[2], '10.20.30.53', 17,
                   pack('!4H', 52000+self.number, 53, len(data)+8, 0), data)


def http(uri, agent):
    return f'GET /{uri} HTTP/1.1\r\nHost: web.test\r\nUser-Agent: {agent}\r\n\r\n'.encode()


for name in ['attack_lab', 'sqli_trigger']:
    with (OUT / (name + '.pcap')).open('wb') as stream:
        cap = Capture(stream)
        for i in range(3 if name == 'attack_lab' else 1):
            cap.tcp(0, 80, http('search?q=UNION%20SELECT', 'LabBrowser/1'))
            if name == 'attack_lab':
                for p in range(12):
                    cap.tcp(1, 8000 + 12*i + p)
                cap.dns()
                cap.tcp(3, 80, http('heartbeat', 'LabBeacon/1'))
                cap.tcp(4, 443, tls_exchange())
        print(name, cap.number, 'frames')
