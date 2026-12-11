"""Isolated Cisco IOS-XE BGP SSH simulator on 127.0.0.1:22111-22112 for pyATS + Genie MCP.

Supports PRE-change and POST-change states controlled by /tmp/pyats_lab_mode.txt ('pre' | 'post')
so pyATS + Genie can take real pre/post snapshots and compute an authentic Genie Diff:
  - PRE:  Both BGP peers (198.51.100.2 AS 65002 & 203.0.113.2 AS 65003) Established, 6 BGP routes.
  - POST: Peer 203.0.113.2 drops to Idle (Admin), 3 Branch-2 prefixes vanish from BGP & routing table.
"""
from __future__ import annotations

import re
import socket
import threading
import time
from pathlib import Path
import paramiko

HOST_KEY = paramiko.RSAKey.generate(2048)
MODE_FILE = Path("/tmp/pyats_lab_mode.txt")


def get_mode() -> str:
    try:
        return MODE_FILE.read_text(encoding="utf-8").strip().lower() or "pre"
    except Exception:
        return "pre"


def bgp_summary_edge1(mode: str) -> str:
    if mode == "post":
        peer2 = "203.0.113.2     4        65003       0      12        0    0    0 00:01:12 Idle (Admin)"
    else:
        peer2 = "203.0.113.2     4        65003     418     415       12    0    0 04:18:22        3"
    return f"""BGP router identifier 192.0.2.1, local AS number 65001
BGP table version is {"18" if mode == "post" else "12"}, main routing table version {"18" if mode == "post" else "12"}
{"3" if mode == "post" else "6"} network entries using {"744" if mode == "post" else "1488"} bytes of memory
{"3" if mode == "post" else "6"} path entries using {"408" if mode == "post" else "816"} bytes of memory

Neighbor        V           AS MsgRcvd MsgSent   TblVer  InQ OutQ Up/Down  State/PfxRcd
198.51.100.2    4        65002     420     419       {"18" if mode == "post" else "12"}    0    0 04:22:10        3
{peer2}
"""


def ip_route_edge1(mode: str) -> str:
    extra = ""
    if mode != "post":
        extra = """      203.0.113.0/24 is variably subnetted, 4 subnets, 2 masks
B        203.0.113.64/26 [20/0] via 203.0.113.2, 04:18:20
B        203.0.113.128/26 [20/0] via 203.0.113.2, 04:18:20
B        203.0.113.192/26 [20/0] via 203.0.113.2, 04:18:20
"""
    return f"""Codes: L - local, C - connected, S - static, R - RIP, M - mobile, B - BGP
       D - EIGRP, EX - EIGRP external, O - OSPF, IA - OSPF inter area

Gateway of last resort is not set

      192.0.2.0/24 is variably subnetted, 2 subnets, 2 masks
C        192.0.2.0/26 is directly connected, GigabitEthernet1
L        192.0.2.1/32 is directly connected, GigabitEthernet1
      198.51.100.0/24 is variably subnetted, 5 subnets, 2 masks
C        198.51.100.0/30 is directly connected, GigabitEthernet2
L        198.51.100.1/32 is directly connected, GigabitEthernet2
B        198.51.100.64/26 [20/0] via 198.51.100.2, 04:22:08
B        198.51.100.128/26 [20/0] via 198.51.100.2, 04:22:08
B        198.51.100.192/26 [20/0] via 198.51.100.2, 04:22:08
C        203.0.113.0/30 is directly connected, GigabitEthernet3
L        203.0.113.1/32 is directly connected, GigabitEthernet3
{extra}"""


def show_logging_edge1(mode: str) -> str:
    if mode == "post":
        return """Syslog logging: enabled (0 messages dropped)
*Dec  5 12:15:01.104: %SYS-5-CONFIG_I: Configured from console by netops on vty0 (127.0.0.1)
*Dec  5 12:15:01.412: %BGP-5-ADJCHANGE: neighbor 203.0.113.2 Down Admin. shutdown
*Dec  5 12:15:01.418: %BGP_SESSION-5-ADJCHANGE: neighbor 203.0.113.2 IPv4 Unicast topology base removed from session  Admin. shutdown
"""
    return """Syslog logging: enabled (0 messages dropped)
*Dec  5 08:00:10.002: %BGP-5-ADJCHANGE: neighbor 198.51.100.2 Up
*Dec  5 08:04:01.118: %BGP-5-ADJCHANGE: neighbor 203.0.113.2 Up
"""


def get_response(router_name: str, cmd: str) -> str:
    low = re.sub(r"\s+", " ", cmd.strip()).lower()
    mode = get_mode()
    if low == "show version":
        return f"""Cisco IOS XE Software, Version 17.09.04a
Cisco IOS Software [Cupertino], Virtual XE Software (X86_64_LINUX_IOSD-UNIVERSALK9-M), Version 17.9.4a, RELEASE SOFTWARE (fc3)
{router_name} uptime is 12 days, 4 hours, 19 minutes
System image file is "bootflash:packages.conf"
cisco C8000V (VXE) processor (revision VXE) with 2028640K/3075K bytes of memory.
Processor board ID 9LABPYATS01
Configuration register is 0x2102
"""
    if low in ("show ip interface brief", "show ip int brief"):
        return """Interface              IP-Address      OK? Method Status                Protocol
GigabitEthernet1       192.0.2.1       YES manual up                    up
GigabitEthernet2       198.51.100.1    YES manual up                    up
GigabitEthernet3       203.0.113.1     YES manual up                    up
Loopback0              192.0.2.254     YES manual up                    up
"""
    if low in ("show ip bgp summary", "show bgp all summary", "show ip bgp all summary", "show bgp ipv4 unicast summary"):
        return bgp_summary_edge1(mode)
    if low in ("show ip route", "show ip route vrf *", "show ip route bgp"):
        return ip_route_edge1(mode)
    if low.startswith("show vrf"):
        return "  Name                             Default RD            Protocols   Interfaces\n"
    if low.startswith("show ipv6 route"):
        return ""
    if low == "show logging":
        return show_logging_edge1(mode)
    if low in ("show running-config", "show running-config | section router bgp"):
        shut = " neighbor 203.0.113.2 shutdown\n" if mode == "post" else ""
        return f"""router bgp 65001
 bgp router-id 192.0.2.1
 neighbor 198.51.100.2 remote-as 65002
 neighbor 203.0.113.2 remote-as 65003
{shut}!
"""
    return ""


class IOSServer(paramiko.ServerInterface):
    def __init__(self) -> None:
        self.event = threading.Event()

    def check_channel_request(self, kind: str, chanid: int) -> int:
        return paramiko.OPEN_SUCCEEDED if kind == "session" else paramiko.OPEN_FAILED_ADMINISTRATIVELY_PROHIBITED

    def check_auth_password(self, username: str, password: str) -> int:
        return paramiko.AUTH_SUCCESSFUL if username == "netops" and password == "lab-ro-pass" else paramiko.AUTH_FAILED

    def get_allowed_auths(self, username: str) -> str:
        return "password"

    def check_channel_shell_request(self, channel: paramiko.Channel) -> bool:
        self.event.set()
        return True

    def check_channel_pty_request(self, channel, term, width, height, pixelwidth, pixelheight, modes) -> bool:
        return True


def handle_client(conn: socket.socket, name: str) -> None:
    transport = paramiko.Transport(conn)
    transport.add_server_key(HOST_KEY)
    server = IOSServer()
    try:
        transport.start_server(server=server)
        chan = transport.accept(10)
        if chan is None:
            return
        server.event.wait(5)
        prompt = f"{name}#"
        chan.send(f"\r\n{prompt}")
        buf = ""
        while not chan.closed:
            try:
                data = chan.recv(4096)
            except Exception:
                break
            if not data:
                break
            for ch in data.decode("utf-8", errors="ignore"):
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
                    if low.startswith(("terminal ", "no logging", "config term")):
                        chan.send(f"{cmd}\r\n{prompt}")
                        continue
                    out = get_response(name, cmd)
                    chan.send(f"{cmd}\r\n{out.replace(chr(10), chr(13) + chr(10))}{prompt}")
                else:
                    buf += ch
    finally:
        try:
            transport.close()
        except Exception:
            pass


def serve_router(name: str, port: int, stop_evt: threading.Event) -> None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("127.0.0.1", port))
    sock.listen(16)
    sock.settimeout(0.5)
    print(f"[SIM] {name} listening on 127.0.0.1:{port}", flush=True)
    while not stop_evt.is_set():
        try:
            conn, _ = sock.accept()
            threading.Thread(target=handle_client, args=(conn, name), daemon=True).start()
        except socket.timeout:
            continue
    sock.close()


def start_all() -> tuple[threading.Event, list[threading.Thread]]:
    MODE_FILE.write_text("pre", encoding="utf-8")
    stop_evt = threading.Event()
    threads = []
    for name, port in [("edge-bgp-01", 22111), ("edge-bgp-02", 22112)]:
        t = threading.Thread(target=serve_router, args=(name, port, stop_evt), daemon=True)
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
