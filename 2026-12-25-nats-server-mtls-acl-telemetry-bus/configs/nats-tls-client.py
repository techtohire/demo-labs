#!/usr/bin/env python3
import json, socket, ssl, sys, time

def nats_connect(host, port, ca_file, user, password, use_tls=True):
    raw = socket.create_connection((host, port), timeout=5)
    info_line = b""
    while not info_line.endswith(b"\r\n"):
        ch = raw.recv(1)
        if not ch:
            break
        info_line += ch
    if not use_tls:
        return raw, info_line.decode(errors="ignore").strip()

    ctx = ssl.create_default_context(cafile=ca_file)
    ctx.check_hostname = False
    sock = ctx.wrap_socket(raw, server_hostname=host)
    connect_cfg = json.dumps({
        "verbose": True, "pedantic": False, "tls_required": True,
        "user": user, "pass": password, "name": f"lab-{user}", "lang": "python3", "version": "1.0"
    })
    sock.sendall(f"CONNECT {connect_cfg}\r\nPING\r\n".encode())
    return sock, info_line.decode(errors="ignore").strip()

def read_lines(sock, timeout=1.5):
    sock.settimeout(timeout)
    buf = b""
    try:
        while True:
            chunk = sock.recv(4096)
            if not chunk:
                break
            buf += chunk
    except socket.timeout:
        pass
    return buf.decode(errors="ignore")

if __name__ == "__main__":
    mode = sys.argv[1]
    host = "172.16.127.10"
    port = 4222
    ca = "/etc/nats/certs/ca.crt"

    if mode == "plaintext-test":
        s, info = nats_connect(host, port, ca, "sensor", "sensor-lab-password", use_tls=False)
        s.sendall(b'CONNECT {"verbose":true,"user":"sensor","pass":"sensor-lab-password"}\r\nPING\r\n')
        resp = read_lines(s, 1.0)
        s.close()
        print(json.dumps({"info": info, "response": resp.strip()}))
    elif mode == "pub":
        subj = sys.argv[2]
        msg = sys.argv[3].encode()
        s, _ = nats_connect(host, port, ca, "sensor", "sensor-lab-password", use_tls=True)
        cipher = s.cipher()
        _ = read_lines(s, 0.5)
        s.sendall(f"PUB {subj} {len(msg)}\r\n".encode() + msg + b"\r\nPING\r\n")
        resp = read_lines(s, 0.8)
        s.close()
        print(json.dumps({"subject": subj, "tls_version": cipher[1] if cipher else "", "cipher": cipher[0] if cipher else "", "response": resp.strip()}))
    elif mode == "sub":
        subj = sys.argv[2]
        wait_s = float(sys.argv[3])
        s, _ = nats_connect(host, port, ca, "soc_reader", "soc-lab-password", use_tls=True)
        cipher = s.cipher()
        _ = read_lines(s, 0.4)
        s.sendall(f"SUB {subj} 1\r\nPING\r\n".encode())
        print("SUB_READY", flush=True)
        resp = read_lines(s, wait_s)
        s.close()
        print(json.dumps({"subject": subj, "tls_version": cipher[1] if cipher else "", "received": resp}))
