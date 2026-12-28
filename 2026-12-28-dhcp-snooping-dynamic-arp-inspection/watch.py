"""One trusted server, one fixed client, one untagged network."""
import socket, subprocess, time
s = socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.htons(3))
s.bind(('p1', 0))
client = bytes.fromhex('020000000002')
expires = 0
s.settimeout(1)
while True:
    if expires and time.monotonic() >= expires:
        subprocess.run('tc filter del dev p2 ingress protocol arp pref 20'.split(), check=True)
        expires = 0
        print('Lease ended. Removed p2 permission.')
    try:
        frame, addr = s.recvfrom(4096)
    except socket.timeout:
        continue
    if addr[2] == socket.PACKET_OUTGOING or frame[12:14] != bytes.fromhex('0800') or frame[23] != 17:
        continue
    udp = frame[14 + 4 * (frame[14] & 15):]
    if udp[:4] != b'\x00C\x00D':
        continue
    reply = udp[8:]
    if reply[:3] != b'\x02\x01\x06' or reply[28:34] != client:
        continue
    if reply[236:240] != bytes.fromhex('63825363'):
        continue
    opts = {}
    data = reply[240:]
    while len(data) >= 2 and data[0] != 255:
        if data[0] == 0:
            data = data[1:]
            continue
        size = data[1]
        opts[data[0]] = data[2:2+size]
        data = data[2+size:]
    if opts.get(53) != b'\x05' or 51 not in opts:
        continue
    ip = socket.inet_ntoa(reply[16:20])
    mac = client.hex(':')
    seconds = int.from_bytes(opts[51], 'big')
    rule = f'tc filter replace dev p2 ingress protocol arp pref 20 handle 1 flower src_mac {mac} arp_sip {ip} arp_sha {mac} action pass'
    subprocess.run(rule.split(), check=True)
    expires = time.monotonic() + seconds
    print('Confirmed on p1 | client port p2 |', ip, mac, seconds, 'seconds')
