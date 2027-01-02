#!/usr/bin/env python3
import os, sys, pty, time, socket, struct, select, subprocess, threading, signal, hashlib

num_eth = int(os.environ.get("IOL_NUM_ETH", "1"))
mem = int(os.environ.get("IOL_MEM", "512"))
hostname = os.environ.get("IOL_HOSTNAME", socket.gethostname())
# Unique IOL app_id (1..511) per container so every IOL router gets unique MAC addresses aabb.cc00.<id>XX!
app_id = int(os.environ.get("IOL_APP_ID", str(1 + (int(hashlib.md5(hostname.encode()).hexdigest()[:4], 16) % 500))))
rem_id = app_id + 512

os.makedirs("/tmp/run", exist_ok=True)
os.makedirs("/tmp/netio0", exist_ok=True)

with open("/tmp/run/NETMAP", "w") as f:
    for idx in range(num_eth * 4):
        slot = idx // 4
        port = idx % 4
        f.write(f"{app_id}:{slot}/{port} {rem_id}:{idx}\n")

cfg_path = "/tmp/run/config"
if not os.path.exists(cfg_path):
    with open(cfg_path, "w") as f:
        f.write(
            f"hostname {hostname}\n"
            "no ip domain lookup\n"
            "no logging console\n"
            "line con 0\n"
            " privilege level 15\n"
            " exec-timeout 0 0\n"
            "end\n"
        )

netio_path = f"/tmp/netio0/{rem_id}"
if os.path.exists(netio_path):
    os.unlink(netio_path)
usock = socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM)
usock.bind(netio_path)
os.chmod(netio_path, 0o777)

time.sleep(2.0)

port_to_raw = {}
raw_to_port = {}
for idx in range(num_eth * 4):
    ifname = f"eth{idx + 1}"
    if os.path.exists(f"/sys/class/net/{ifname}"):
        subprocess.run(["ip", "link", "set", ifname, "up", "promisc", "on"], check=False)
        rs = socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.htons(0x0003))
        rs.bind((ifname, 0))
        port_to_raw[idx] = rs
        raw_to_port[rs] = idx
        print(f"[iol-bridge] app_id={app_id} Ethernet{idx//4}/{idx%4} <-> {ifname}", flush=True)

master_fd, slave_fd = pty.openpty()
proc = subprocess.Popen(
    ["/binary.iol", "-n", "256", "-cconfig", "-e", str(num_eth), "-s", "0", "-m", str(mem), str(app_id)],
    cwd="/tmp/run",
    stdin=slave_fd,
    stdout=slave_fd,
    stderr=slave_fd,
    close_fds=True,
    env={**os.environ, "HOME": "/"},
)
os.close(slave_fd)

csock_path = "/tmp/console.sock"
if os.path.exists(csock_path):
    os.unlink(csock_path)
srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
srv.bind(csock_path)
srv.listen(5)
clients = []
clients_lock = threading.Lock()

def console_loop():
    while True:
        rlist = [srv, master_fd] + list(clients)
        try:
            rd, _, _ = select.select(rlist, [], [], 0.5)
        except Exception:
            continue
        for r in rd:
            if r is srv:
                c, _ = srv.accept()
                c.setblocking(False)
                with clients_lock:
                    clients.append(c)
            elif r is master_fd:
                try:
                    data = os.read(master_fd, 4096)
                except OSError:
                    return
                with clients_lock:
                    dead = []
                    for c in clients:
                        try: c.sendall(data)
                        except Exception: dead.append(c)
                    for c in dead:
                        clients.remove(c)
                        try: c.close()
                        except Exception: pass
            else:
                try:
                    data = r.recv(4096)
                    if not data:
                        with clients_lock:
                            if r in clients: clients.remove(r)
                        r.close()
                    else:
                        os.write(master_fd, data)
                except Exception:
                    with clients_lock:
                        if r in clients: clients.remove(r)
                    try: r.close()
                    except Exception: pass

threading.Thread(target=console_loop, daemon=True).start()

def handle_sig(signum, frame):
    proc.terminate()
    sys.exit(0)
signal.signal(signal.SIGTERM, handle_sig)
signal.signal(signal.SIGINT, handle_sig)

iol_sock_path = f"/tmp/netio0/{app_id}"
rlist = [usock] + list(port_to_raw.values())
while proc.poll() is None:
    try:
        readable, _, _ = select.select(rlist, [], [], 0.5)
    except Exception:
        continue
    for s in readable:
        if s is usock:
            try:
                data, _ = usock.recvfrom(65535)
            except Exception:
                continue
            if len(data) <= 8:
                continue
            dst_id, src_id, dst_if, src_if, msg_type, _pad = struct.unpack("!HHBBBB", data[:8])
            idx = dst_if if dst_if in port_to_raw else ((dst_if >> 4) + (dst_if & 0x0f) * 4)
            rs = port_to_raw.get(idx)
            if rs is not None:
                try:
                    rs.send(data[8:])
                except Exception:
                    pass
        else:
            port_idx = raw_to_port[s]
            try:
                frame, addr = s.recvfrom(65535)
            except Exception:
                continue
            if addr[2] == socket.PACKET_OUTGOING:
                continue
            slot = port_idx // 4
            port = port_idx % 4
            iol_dst_if = (port << 4) | slot
            iol_src_if = port_idx
            hdr = struct.pack("!HHBBBB", app_id, rem_id, iol_dst_if, iol_src_if, 1, 0)
            if os.path.exists(iol_sock_path):
                try:
                    usock.sendto(hdr + frame, iol_sock_path)
                except Exception:
                    pass
