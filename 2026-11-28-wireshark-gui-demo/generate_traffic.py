#!/usr/bin/env python3
"""Generate clean, repeatable RFC 5737 lab traffic (ICMP, DNS, HTTP) across ws-lab0."""
import socket
import struct
import subprocess
import time

SERVER_IP = "198.51.100.10"


def build_dns_query(txid: int, hostname: str) -> bytes:
    header = struct.pack("!HHHHHH", txid, 0x0100, 1, 0, 0, 0)
    qname = b"".join(
        bytes([len(p)]) + p.encode("ascii") for p in hostname.split(".")
    ) + b"\x00"
    return header + qname + struct.pack("!HH", 1, 1)


def send_dns_query(txid: int, hostname: str):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(2.0)
    sock.sendto(build_dns_query(txid, hostname), (SERVER_IP, 53))
    data, _ = sock.recvfrom(512)
    sock.close()
    rcode = data[3] & 0x0F
    print(f"DNS {hostname} -> rcode={rcode} ({len(data)} bytes)")


def send_http_get(path: str):
    sock = socket.create_connection((SERVER_IP, 80), timeout=3.0)
    req = (
        f"GET {path} HTTP/1.1\r\n"
        f"Host: portal.lab.internal\r\n"
        f"User-Agent: NetTechLabClient/1.0\r\n"
        f"Accept: */*\r\n"
        f"Connection: close\r\n\r\n"
    ).encode("ascii")
    sock.sendall(req)
    chunks = []
    while True:
        buf = sock.recv(4096)
        if not buf:
            break
        chunks.append(buf)
    sock.close()
    resp = b"".join(chunks).decode("utf-8", errors="replace")
    status_line = resp.splitlines()[0] if resp else "(empty)"
    print(f"HTTP GET {path} -> {status_line}")


def main():
    print("1. Sending 2 ICMP echo requests to 198.51.100.10...")
    subprocess.run(
        ["ping", "-c", "2", "-i", "0.3", "-I", "ws-lab0", SERVER_IP],
        check=True,
        stdout=subprocess.DEVNULL,
    )
    time.sleep(0.3)

    print("2. Sending DNS queries to 198.51.100.10:53...")
    send_dns_query(0x1042, "portal.lab.internal")
    time.sleep(0.25)
    send_dns_query(0x1043, "unknown.lab.internal")
    time.sleep(0.3)

    print("3. Sending HTTP requests to portal.lab.internal (198.51.100.10:80)...")
    send_http_get("/status")
    time.sleep(0.3)
    send_http_get("/health")
    time.sleep(0.3)
    send_http_get("/missing")
    print("Done: lab traffic exchange complete.")


if __name__ == "__main__":
    main()
