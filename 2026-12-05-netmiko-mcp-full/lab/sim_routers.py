"""Lightweight isolated 3-router Cisco IOS SSH simulator on 127.0.0.1 (ports 22101-22103).

Simulates realistic Cisco IOS show command output (compatible with Netmiko cisco_ios
and ntc-templates TextFSM parsing) for the 'Why Can't Branch2 Reach the DC?' lab:
  - dc-core-01  (127.0.0.1:22101): Healthy DC core router, Gi0/2 MTU 1500
  - branch1-rtr (127.0.0.1:22102): Healthy Branch1 router, OSPF FULL to 192.0.2.1
  - branch2-rtr (127.0.0.1:22103): Broken Branch2 router, OSPF stuck in EXSTART/DR
    due to IP MTU 1400 mismatch on GigabitEthernet0/0 (missing 192.0.2.0/24 route)
"""
from __future__ import annotations

import re
import socket
import threading
import time
import paramiko

HOST_KEY = paramiko.RSAKey.generate(2048)

ROUTERS = {
    "dc-core-01": {
        "port": 22101,
        "prompt": "dc-core-01#",
        "commands": {
            "show version": """Cisco IOS XE Software, Version 17.09.04a
Cisco IOS Software [Cupertino], Virtual XE Software (X86_64_LINUX_IOSD-UNIVERSALK9-M), Version 17.9.4a, RELEASE SOFTWARE (fc3)
dc-core-01 uptime is 14 days, 6 hours, 22 minutes
System image file is "bootflash:packages.conf"
cisco C8000V (VXE) processor (revision VXE) with 2028640K/3075K bytes of memory.
Processor board ID 9LABDC00001
Configuration register is 0x2102
""",
            "show ip interface brief": """Interface              IP-Address      OK? Method Status                Protocol
GigabitEthernet0/0     192.0.2.1       YES manual up                    up
GigabitEthernet0/1     198.51.100.1    YES manual up                    up
GigabitEthernet0/2     203.0.113.1     YES manual up                    up
Loopback0              192.0.2.254     YES manual up                    up
""",
            "show ip ospf neighbor": """Neighbor ID     Pri   State           Dead Time   Address         Interface
198.51.100.254    1   FULL/DR         00:00:34    198.51.100.2    GigabitEthernet0/1
203.0.113.254     1   EXSTART/BDR     00:00:31    203.0.113.2     GigabitEthernet0/2
""",
            "show ip route": """Codes: L - local, C - connected, S - static, R - RIP, M - mobile, B - BGP
       D - EIGRP, EX - EIGRP external, O - OSPF, IA - OSPF inter area

Gateway of last resort is not set

      192.0.2.0/24 is variably subnetted, 3 subnets, 2 masks
C        192.0.2.0/26 is directly connected, GigabitEthernet0/0
L        192.0.2.1/32 is directly connected, GigabitEthernet0/0
C        192.0.2.254/32 is directly connected, Loopback0
      198.51.100.0/24 is variably subnetted, 3 subnets, 2 masks
C        198.51.100.0/30 is directly connected, GigabitEthernet0/1
L        198.51.100.1/32 is directly connected, GigabitEthernet0/1
O        198.51.100.128/26 [110/2] via 198.51.100.2, 14d06h, GigabitEthernet0/1
      203.0.113.0/24 is variably subnetted, 2 subnets, 2 masks
C        203.0.113.0/30 is directly connected, GigabitEthernet0/2
L        203.0.113.1/32 is directly connected, GigabitEthernet0/2
""",
            "show ip ospf interface gigabitethernet0/2": """GigabitEthernet0/2 is up, line protocol is up
  Internet Address 203.0.113.1/30, Interface ID 4, Area 0
  Attached via Network Statement
  Process ID 1, Router ID 192.0.2.254, Network Type BROADCAST, Cost: 1
  Topology-MTID    Cost    Disabled    Shutdown      Topology Name
        0           1         no          no            Base
  Transmit Delay is 1 sec, State DR, Priority 1
  Designated Router (ID) 192.0.2.254, Interface address 203.0.113.1
  Backup Designated router (ID) 203.0.113.254, Interface address 203.0.113.2
  Timer intervals configured, Hello 10, Dead 40, Wait 40, Retransmit 5
  IP MTU 1500
""",
            "show interfaces gigabitethernet0/2": """GigabitEthernet0/2 is up, line protocol is up
  Hardware is vNIC, address is 5254.0001.0002 (bia 5254.0001.0002)
  Description: WAN Link to branch2-rtr
  Internet address is 203.0.113.1/30
  MTU 1500 bytes, BW 1000000 Kbit/sec, DLY 10 usec,
     reliability 255/255, txload 1/255, rxload 1/255
""",
            "show logging": """Syslog logging: enabled (0 messages dropped, 0 messages rate-limited)
*Dec  5 11:41:02.114: %OSPF-5-ADJCHG: Process 1, Nbr 203.0.113.254 on GigabitEthernet0/2 from EXSTART to DOWN, Neighbor Down: Too many retransmissions
*Dec  5 11:41:44.208: %OSPF-5-ADJCHG: Process 1, Nbr 203.0.113.254 on GigabitEthernet0/2 from INIT to 2WAY
*Dec  5 11:41:44.212: %OSPF-5-ADJCHG: Process 1, Nbr 203.0.113.254 on GigabitEthernet0/2 from 2WAY to EXSTART
""",
        },
    },
    "branch1-rtr": {
        "port": 22102,
        "prompt": "branch1-rtr#",
        "commands": {
            "show version": """Cisco IOS XE Software, Version 17.09.04a
Cisco IOS Software [Cupertino], Virtual XE Software (X86_64_LINUX_IOSD-UNIVERSALK9-M), Version 17.9.4a, RELEASE SOFTWARE (fc3)
branch1-rtr uptime is 14 days, 6 hours, 19 minutes
System image file is "bootflash:packages.conf"
cisco C8000V (VXE) processor (revision VXE) with 2028640K/3075K bytes of memory.
Processor board ID 9LABBR10001
Configuration register is 0x2102
""",
            "show ip interface brief": """Interface              IP-Address      OK? Method Status                Protocol
GigabitEthernet0/0     198.51.100.2    YES manual up                    up
GigabitEthernet0/1     198.51.100.129  YES manual up                    up
Loopback0              198.51.100.254  YES manual up                    up
""",
            "show ip ospf neighbor": """Neighbor ID     Pri   State           Dead Time   Address         Interface
192.0.2.254       1   FULL/BDR        00:00:37    198.51.100.1    GigabitEthernet0/0
""",
            "show ip route": """Codes: L - local, C - connected, S - static, R - RIP, M - mobile, B - BGP
       D - EIGRP, EX - EIGRP external, O - OSPF, IA - OSPF inter area

Gateway of last resort is not set

      192.0.2.0/24 is variably subnetted, 2 subnets, 2 masks
O        192.0.2.0/26 [110/2] via 198.51.100.1, 14d06h, GigabitEthernet0/0
O        192.0.2.254/32 [110/2] via 198.51.100.1, 14d06h, GigabitEthernet0/0
      198.51.100.0/24 is variably subnetted, 4 subnets, 2 masks
C        198.51.100.0/30 is directly connected, GigabitEthernet0/0
L        198.51.100.2/32 is directly connected, GigabitEthernet0/0
C        198.51.100.128/26 is directly connected, GigabitEthernet0/1
C        198.51.100.254/32 is directly connected, Loopback0
""",
            "show ip ospf interface gigabitethernet0/0": """GigabitEthernet0/0 is up, line protocol is up
  Internet Address 198.51.100.2/30, Interface ID 2, Area 0
  Process ID 1, Router ID 198.51.100.254, Network Type BROADCAST, Cost: 1
  Timer intervals configured, Hello 10, Dead 40, Wait 40, Retransmit 5
  IP MTU 1500
""",
            "show interfaces gigabitethernet0/0": """GigabitEthernet0/0 is up, line protocol is up
  Hardware is vNIC, address is 5254.0002.0000 (bia 5254.0002.0000)
  Description: WAN Link to dc-core-01
  Internet address is 198.51.100.2/30
  MTU 1500 bytes, BW 1000000 Kbit/sec, DLY 10 usec,
""",
            "show logging": """Syslog logging: enabled (0 messages dropped, 0 messages rate-limited)
*Nov 21 05:22:10.004: %OSPF-5-ADJCHG: Process 1, Nbr 192.0.2.254 on GigabitEthernet0/0 from LOADING to FULL, Loading Done
""",
        },
    },
    "branch2-rtr": {
        "port": 22103,
        "prompt": "branch2-rtr#",
        "commands": {
            "show version": """Cisco IOS XE Software, Version 17.09.04a
Cisco IOS Software [Cupertino], Virtual XE Software (X86_64_LINUX_IOSD-UNIVERSALK9-M), Version 17.9.4a, RELEASE SOFTWARE (fc3)
branch2-rtr uptime is 2 days, 3 hours, 11 minutes
System image file is "bootflash:packages.conf"
cisco C8000V (VXE) processor (revision VXE) with 2028640K/3075K bytes of memory.
Processor board ID 9LABBR20001
Configuration register is 0x2102
""",
            "show ip interface brief": """Interface              IP-Address      OK? Method Status                Protocol
GigabitEthernet0/0     203.0.113.2     YES manual up                    up
GigabitEthernet0/1     203.0.113.129   YES manual up                    up
Loopback0              203.0.113.254   YES manual up                    up
""",
            "show ip ospf neighbor": """Neighbor ID     Pri   State           Dead Time   Address         Interface
192.0.2.254       1   EXSTART/DR      00:00:32    203.0.113.1     GigabitEthernet0/0
""",
            "show ip route": """Codes: L - local, C - connected, S - static, R - RIP, M - mobile, B - BGP
       D - EIGRP, EX - EIGRP external, O - OSPF, IA - OSPF inter area

Gateway of last resort is not set

      203.0.113.0/24 is variably subnetted, 4 subnets, 2 masks
C        203.0.113.0/30 is directly connected, GigabitEthernet0/0
L        203.0.113.2/32 is directly connected, GigabitEthernet0/0
C        203.0.113.128/26 is directly connected, GigabitEthernet0/1
C        203.0.113.254/32 is directly connected, Loopback0
""",
            "show ip ospf interface gigabitethernet0/0": """GigabitEthernet0/0 is up, line protocol is up
  Internet Address 203.0.113.2/30, Interface ID 2, Area 0
  Attached via Network Statement
  Process ID 1, Router ID 203.0.113.254, Network Type BROADCAST, Cost: 1
  Designated Router (ID) 192.0.2.254, Interface address 203.0.113.1
  Backup Designated router (ID) 203.0.113.254, Interface address 203.0.113.2
  Timer intervals configured, Hello 10, Dead 40, Wait 40, Retransmit 5
  IP MTU 1400
""",
            "show interfaces gigabitethernet0/0": """GigabitEthernet0/0 is up, line protocol is up
  Hardware is vNIC, address is 5254.0003.0000 (bia 5254.0003.0000)
  Description: WAN Link to dc-core-01 (MTU 1400 misconfigured during maintenance)
  Internet address is 203.0.113.2/30
  MTU 1400 bytes, BW 1000000 Kbit/sec, DLY 10 usec,
     reliability 255/255, txload 1/255, rxload 1/255
""",
            "show logging": """Syslog logging: enabled (0 messages dropped, 0 messages rate-limited)
*Dec  5 11:39:15.402: %OSPF-5-ADJCHG: Process 1, Nbr 192.0.2.254 on GigabitEthernet0/0 from EXSTART to DOWN, Neighbor Down: Too many retransmissions
*Dec  5 11:40:02.881: %OSPF-4-ERRRCV: Received invalid packet: DBD MTU mismatch (received 1500, local 1400) from 203.0.113.1 on GigabitEthernet0/0
*Dec  5 11:41:02.119: %OSPF-5-ADJCHG: Process 1, Nbr 192.0.2.254 on GigabitEthernet0/0 from 2WAY to EXSTART
""",
        },
    },
}


class IOSServer(paramiko.ServerInterface):
    def __init__(self) -> None:
        self.event = threading.Event()

    def check_channel_request(self, kind: str, chanid: int) -> int:
        return paramiko.OPEN_SUCCEEDED if kind == "session" else paramiko.OPEN_FAILED_ADMINISTRATIVELY_PROHIBITED

    def check_auth_password(self, username: str, password: str) -> int:
        if username == "netops" and password == "lab-ro-pass":
            return paramiko.AUTH_SUCCESSFUL
        return paramiko.AUTH_FAILED

    def get_allowed_auths(self, username: str) -> str:
        return "password"

    def check_channel_shell_request(self, channel: paramiko.Channel) -> bool:
        self.event.set()
        return True

    def check_channel_pty_request(self, channel, term, width, height, pixelwidth, pixelheight, modes) -> bool:
        return True


def apply_pipe(output: str, pipe_expr: str) -> str:
    m = re.match(r"^(include|exclude|begin|count)\s*(.*)$", pipe_expr.strip(), re.I)
    if not m:
        return output
    op, pat = m.group(1).lower(), m.group(2).strip()
    lines = output.splitlines()
    if op == "include":
        return "\n".join(ln for ln in lines if re.search(pat, ln, re.I)) + "\n"
    if op == "exclude":
        return "\n".join(ln for ln in lines if not re.search(pat, ln, re.I)) + "\n"
    if op == "begin":
        for i, ln in enumerate(lines):
            if re.search(pat, ln, re.I):
                return "\n".join(lines[i:]) + "\n"
        return ""
    if op == "count":
        cnt = sum(1 for ln in lines if (not pat or re.search(pat, ln, re.I)))
        return f"Number of lines which match regexp = {cnt}\n"
    return output


def handle_client(conn: socket.socket, spec: dict) -> None:
    transport = paramiko.Transport(conn)
    transport.add_server_key(HOST_KEY)
    server = IOSServer()
    try:
        transport.start_server(server=server)
        chan = transport.accept(10)
        if chan is None:
            return
        server.event.wait(5)
        prompt = spec["prompt"]
        chan.send(f"\r\n{prompt}")
        buf = ""
        while not chan.closed:
            try:
                data = chan.recv(4096)
            except Exception:
                break
            if not data:
                break
            text = data.decode("utf-8", errors="ignore")
            for ch in text:
                if ch in ("\r", "\n"):
                    cmd = buf.strip()
                    buf = ""
                    if not cmd:
                        chan.send(f"\r\n{prompt}")
                        continue
                    low = re.sub(r"\s+", " ", cmd).lower()
                    if low in ("exit", "quit", "logout"):
                        try:
                            chan.send(f"{cmd}\r\n")
                            chan.close()
                        except Exception:
                            pass
                        return
                    if low.startswith("terminal "):
                        chan.send(f"{cmd}\r\n{prompt}")
                        continue
                    base_cmd, pipe_expr = (low.split("|", 1) + [""])[:2]
                    base_cmd = base_cmd.strip()
                    out = spec["commands"].get(base_cmd)
                    if out is None and base_cmd == "show ip route ospf":
                        out = "\n".join(ln for ln in spec["commands"]["show ip route"].splitlines() if ln.startswith(("Codes:", " ", "O "))) + "\n"
                    if out is None and base_cmd == "show ip ospf interface":
                        for k, v in spec["commands"].items():
                            if k.startswith("show ip ospf interface "):
                                out = v
                                break
                    if out is None:
                        out = f"% Invalid input detected at '^' marker (command: {cmd})\n"
                    elif pipe_expr.strip():
                        out = apply_pipe(out, pipe_expr)
                    chan.send(f"{cmd}\r\n{out.replace(chr(10), chr(13) + chr(10))}{prompt}")
                else:
                    buf += ch
    finally:
        transport.close()


def serve_router(name: str, spec: dict, stop_evt: threading.Event) -> None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("127.0.0.1", spec["port"]))
    sock.listen(16)
    sock.settimeout(0.5)
    print(f"[SIM] {name} listening on 127.0.0.1:{spec['port']}", flush=True)
    while not stop_evt.is_set():
        try:
            conn, _ = sock.accept()
            threading.Thread(target=handle_client, args=(conn, spec), daemon=True).start()
        except socket.timeout:
            continue
    sock.close()


def start_all() -> tuple[threading.Event, list[threading.Thread]]:
    stop_evt = threading.Event()
    threads = []
    for name, spec in ROUTERS.items():
        t = threading.Thread(target=serve_router, args=(name, spec, stop_evt), daemon=True)
        t.start()
        threads.append(t)
    time.sleep(0.4)
    return stop_evt, threads


if __name__ == "__main__":
    stop_evt, _ = start_all()
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        stop_evt.set()
