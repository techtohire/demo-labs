#!/usr/bin/env python3
"""configs/send_netflow_v9.py — Emits RFC 3954 NetFlow v9 Template + Multi-Flow Data Datagrams to GoFlow2 (:2055)."""
import json
import os
import socket
import struct
import sys
import time

COLLECTOR_IP = os.environ.get("GOFLOW2_IP", "172.16.88.10")
COLLECTOR_PORT = int(os.environ.get("GOFLOW2_PORT", "2055"))


def build_nfv9_packet(seq: int, obs_id: int, flows: list[tuple]) -> bytes:
    now = int(time.time())
    hdr = struct.pack("!HHIIII", 9, 2, 120000 + seq * 1000, now, seq, obs_id)
    fields = [
        (8, 4),   # IPV4_SRC_ADDR
        (12, 4),  # IPV4_DST_ADDR
        (7, 2),   # L4_SRC_PORT
        (11, 2),  # L4_DST_PORT
        (4, 1),   # PROTOCOL
        (2, 4),   # IN_PKTS
        (1, 4),   # IN_BYTES
        (16, 4),  # SRC_AS
        (17, 4),  # DST_AS
    ]
    tmpl_body = struct.pack("!HH", 256, len(fields)) + b"".join(struct.pack("!HH", t, l) for t, l in fields)
    tmpl_fs = struct.pack("!HH", 0, 4 + len(tmpl_body)) + tmpl_body

    data_body = b"".join(
        struct.pack("!4s4sHHBIIII", socket.inet_aton(src), socket.inet_aton(dst), sp, dp, proto, pkts, octs, sas, das)
        for src, dst, sp, dp, proto, pkts, octs, sas, das in flows
    )
    pad = (4 - ((4 + len(data_body)) % 4)) % 4
    data_body += b"\x00" * pad
    data_fs = struct.pack("!HH", 256, 4 + len(data_body)) + data_body
    return hdr + tmpl_fs + data_fs


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "legit"
    if mode == "spoof":
        flows = [("203.0.113.250", "172.16.88.99", 60000, 9999, 6, 9999, 9999999, 65999, 65998)]
        obs_id = 999
    else:
        flows = [
            ("10.88.10.50", "198.51.100.44", 51234, 443, 6,  42, 61440, 65101, 65200),
            ("10.88.10.60", "203.0.113.53",  44210, 53,  17, 4,  384,   65101, 65201),
            ("10.88.10.10", "198.51.100.1",  49152, 179, 6,  18, 2160,  65101, 65200),
            ("10.88.10.75", "198.51.100.22", 52100, 22,  6,  25, 14800, 65101, 65202),
        ]
        obs_id = 100

    pkt = build_nfv9_packet(seq=1, obs_id=obs_id, flows=flows)
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.sendto(pkt, (COLLECTOR_IP, COLLECTOR_PORT))
    sock.close()
    print(json.dumps({"sent": True, "mode": mode, "bytes": len(pkt), "flows": len(flows), "obs_id": obs_id}))


if __name__ == "__main__":
    main()
