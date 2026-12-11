"""Isolated Junos NETCONF-over-SSH simulator on 127.0.0.1:22830-22831 for Juniper junos-mcp-server.

Speaks authentic NETCONF 1.0 (]]>]]> framing) compatible with PyEZ (junos-eznc + ncclient):
  - mx-edge-01    (127.0.0.1:22830): Compliant MX204 edge router (Junos 23.4R2-S2, BGP Established, SSH-only)
  - srx-branch-01 (127.0.0.1:22831): Non-compliant SRX345 branch router (telnet enabled, ssh root-login allow,
    BGP peer 203.0.113.2 stuck in Active, plus rollback 1 diff showing the risky changes)
"""
from __future__ import annotations

import html
import re
import socket
import threading
import time
import paramiko

HOST_KEY = paramiko.RSAKey.generate(2048)
DELIM = "]]>]]>"

HELLO_XML = """<?xml version="1.0" encoding="UTF-8"?>
<hello xmlns="urn:ietf:params:xml:ns:netconf:base:1.0">
  <capabilities>
    <capability>urn:ietf:params:netconf:base:1.0</capability>
    <capability>urn:ietf:params:netconf:capability:candidate:1.0</capability>
    <capability>urn:ietf:params:netconf:capability:confirmed-commit:1.0</capability>
    <capability>urn:ietf:params:netconf:capability:validate:1.0</capability>
    <capability>http://xml.juniper.net/netconf/junos/1.0</capability>
  </capabilities>
  <session-id>1042</session-id>
</hello>"""

DEVICES = {
    "mx-edge-01": {
        "port": 22830,
        "hostname": "mx-edge-01",
        "model": "MX204",
        "serial": "JN123456MX01",
        "version": "23.4R2-S2.1",
        "config_text": """version 23.4R2-S2.1;
system {
    host-name mx-edge-01;
    services {
        ssh {
            root-login deny;
            protocol-version v2;
        }
        netconf {
            ssh;
        }
    }
    ntp {
        server 192.0.2.10;
    }
}
interfaces {
    ge-0/0/0 {
        description "DC Core Uplink";
        unit 0 {
            family inet {
                address 192.0.2.1/26;
            }
        }
    }
    lo0 {
        unit 0 {
            family inet {
                address 192.0.2.254/32;
            }
        }
    }
}
protocols {
    bgp {
        group EBGP-PEERS {
            type external;
            neighbor 198.51.100.2 {
                peer-as 65002;
            }
        }
    }
}
""",
        "config_set": """set version 23.4R2-S2.1
set system host-name mx-edge-01
set system services ssh root-login deny
set system services ssh protocol-version v2
set system services netconf ssh
set system ntp server 192.0.2.10
set interfaces ge-0/0/0 description "DC Core Uplink"
set interfaces ge-0/0/0 unit 0 family inet address 192.0.2.1/26
set protocols bgp group EBGP-PEERS type external
set protocols bgp group EBGP-PEERS neighbor 198.51.100.2 peer-as 65002
""",
        "diff_rollback_1": "[edit system ntp]\n+   server 192.0.2.10;\n",
        "commands": {
            "show bgp summary": """Threading mode: BGP I/O
Default eBGP mode: advertise - accept, receive - accept
Groups: 1 Peers: 1 Down peers: 0
Table          Tot Paths  Act Paths Suppressed    History Damp State    Pending
inet.0
                       4          4          0          0          0          0
Peer                     AS      InPkt     OutPkt    OutQ   Flaps Last Up/Dwn State|#Active/Received/Accepted/Damped...
198.51.100.2          65002        512        510       0       0     6d 4:12 Establ
  inet.0: 4/4/4/0
""",
            "show interfaces terse": """Interface               Admin Link Proto    Local                 Remote
ge-0/0/0                up    up
ge-0/0/0.0              up    up   inet     192.0.2.1/26
lo0                     up    up
lo0.0                   up    up   inet     192.0.2.254         --> 0/0
""",
            "show system alarms": "No alarms currently active\n",
            "show version": "Hostname: mx-edge-01\nModel: mx204\nJunos: 23.4R2-S2.1\n",
        },
    },
    "srx-branch-01": {
        "port": 22831,
        "hostname": "srx-branch-01",
        "model": "SRX345",
        "serial": "JN987654SRX1",
        "version": "23.4R2-S2.1",
        "config_text": """version 23.4R2-S2.1;
system {
    host-name srx-branch-01;
    services {
        ssh {
            root-login allow;
            protocol-version v2;
        }
        telnet;
        netconf {
            ssh;
        }
    }
}
interfaces {
    ge-0/0/0 {
        description "Branch WAN Uplink";
        unit 0 {
            family inet {
                address 203.0.113.1/30;
            }
        }
    }
}
protocols {
    bgp {
        group BRANCH-WAN {
            type external;
            neighbor 203.0.113.2 {
                peer-as 65003;
            }
        }
    }
}
""",
        "config_set": """set version 23.4R2-S2.1
set system host-name srx-branch-01
set system services ssh root-login allow
set system services ssh protocol-version v2
set system services telnet
set system services netconf ssh
set interfaces ge-0/0/0 description "Branch WAN Uplink"
set interfaces ge-0/0/0 unit 0 family inet address 203.0.113.1/30
set protocols bgp group BRANCH-WAN type external
set protocols bgp group BRANCH-WAN neighbor 203.0.113.2 peer-as 65003
""",
        "diff_rollback_1": """[edit system services ssh]
-   root-login deny;
+   root-login allow;
[edit system services]
+   telnet;
""",
        "commands": {
            "show bgp summary": """Threading mode: BGP I/O
Groups: 1 Peers: 1 Down peers: 1
Table          Tot Paths  Act Paths Suppressed    History Damp State    Pending
inet.0
                       0          0          0          0          0          0
Peer                     AS      InPkt     OutPkt    OutQ   Flaps Last Up/Dwn State|#Active/Received/Accepted/Damped...
203.0.113.2           65003          0         14       0       2       14:22 Active
""",
            "show interfaces terse": """Interface               Admin Link Proto    Local                 Remote
ge-0/0/0                up    up
ge-0/0/0.0              up    up   inet     203.0.113.1/30
lo0                     up    up
lo0.0                   up    up   inet     203.0.113.254       --> 0/0
""",
            "show system alarms": "1 alarms currently active\nAlarm time               Class  Description\n2026-12-05 11:20:00 UTC  Minor  Rescue configuration is not set\n",
            "show version": "Hostname: srx-branch-01\nModel: srx345\nJunos: 23.4R2-S2.1\n",
        },
    },
}


def build_rpc_reply(spec: dict, rpc_xml: str) -> str:
    m_id = re.search(r'message-id=["\']([^"\']+)["\']', rpc_xml)
    msg_id = m_id.group(1) if m_id else "1"

    if "close-session" in rpc_xml:
        return f'<rpc-reply xmlns="urn:ietf:params:xml:ns:netconf:base:1.0" message-id="{msg_id}"><ok/></rpc-reply>'

    if "get-software-information" in rpc_xml:
        body = f"""<software-information>
  <host-name>{spec['hostname']}</host-name>
  <product-model>{spec['model']}</product-model>
  <product-name>{spec['model']}</product-name>
  <junos-version>{spec['version']}</junos-version>
  <package-information><name>os-kernel</name><comment>JUNOS OS Kernel 64-bit [{spec['version']}]</comment></package-information>
</software-information>"""
    elif "get-chassis-inventory" in rpc_xml:
        body = f"""<chassis-inventory><chassis><name>Chassis</name><serial-number>{spec['serial']}</serial-number><description>{spec['model']}</description></chassis></chassis-inventory>"""
    elif "get-route-engine-information" in rpc_xml:
        body = f"""<route-engine-information><route-engine><slot>0</slot><mastership-state>master</mastership-state><status>OK</status><model>RE-S-1600x8</model><up-time>6 days, 4 hours, 12 minutes</up-time></route-engine></route-engine-information>"""
    elif "get-system-uptime-information" in rpc_xml:
        body = """<system-uptime-information><current-time><date-time>2026-12-05 13:15:00 UTC</date-time></current-time><uptime-information><up-time>6 days, 4 hours, 12 minutes</up-time></uptime-information></system-uptime-information>"""
    elif "get-configuration" in rpc_xml:
        if 'compare="rollback"' in rpc_xml:
            body = f"<configuration-information><configuration-output>{html.escape(spec['diff_rollback_1'])}</configuration-output></configuration-information>"
        elif 'format="set"' in rpc_xml:
            body = f"<configuration-set>{html.escape(spec['config_set'])}</configuration-set>"
        else:
            body = f"<configuration-text>{html.escape(spec['config_text'])}</configuration-text>"
    elif "<command" in rpc_xml:
        m_cmd = re.search(r"<command[^>]*>(.*?)</command>", rpc_xml, re.S)
        cmd = re.sub(r"\s+", " ", (m_cmd.group(1) if m_cmd else "").strip()).lower()
        if "compare rollback" in cmd:
            out = spec["diff_rollback_1"]
        elif cmd.startswith("show configuration") and "display set" in cmd:
            out = spec["config_set"]
        elif cmd.startswith("show configuration"):
            out = spec["config_text"]
        else:
            out = spec["commands"].get(cmd, f"Output for '{cmd}' on {spec['hostname']} (simulated)\n")
        body = f"<output>{html.escape(out)}</output>"
    else:
        body = "<ok/>"

    return f'<rpc-reply xmlns="urn:ietf:params:xml:ns:netconf:base:1.0" message-id="{msg_id}">{body}</rpc-reply>'


class NetconfSSHServer(paramiko.ServerInterface):
    def __init__(self) -> None:
        self.event = threading.Event()

    def check_channel_request(self, kind: str, chanid: int) -> int:
        return paramiko.OPEN_SUCCEEDED if kind == "session" else paramiko.OPEN_FAILED_ADMINISTRATIVELY_PROHIBITED

    def check_auth_password(self, username: str, password: str) -> int:
        return paramiko.AUTH_SUCCESSFUL if username == "junos-audit" and password == "lab-ro-pass" else paramiko.AUTH_FAILED

    def get_allowed_auths(self, username: str) -> str:
        return "password"

    def check_channel_subsystem_request(self, channel: paramiko.Channel, name: str) -> bool:
        if name == "netconf":
            self.event.set()
            return True
        return False


def handle_client(conn: socket.socket, spec: dict) -> None:
    transport = paramiko.Transport(conn)
    transport.add_server_key(HOST_KEY)
    server = NetconfSSHServer()
    try:
        transport.start_server(server=server)
        chan = transport.accept(10)
        if chan is None:
            return
        server.event.wait(5)
        chan.send((HELLO_XML + "\n" + DELIM).encode("utf-8"))
        buf = ""
        while not chan.closed:
            try:
                data = chan.recv(8192)
            except Exception:
                break
            if not data:
                break
            buf += data.decode("utf-8", errors="ignore")
            while DELIM in buf:
                frame, buf = buf.split(DELIM, 1)
                frame = frame.strip()
                if not frame or "<hello" in frame or "rpc" not in frame:
                    continue
                reply = build_rpc_reply(spec, frame)
                chan.send((reply + "\n" + DELIM).encode("utf-8"))
                if "close-session" in frame:
                    try:
                        chan.close()
                    except Exception:
                        pass
                    return
    finally:
        try:
            transport.close()
        except Exception:
            pass


def serve_device(name: str, spec: dict, stop_evt: threading.Event) -> None:
    sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    sock.bind(("127.0.0.1", spec["port"]))
    sock.listen(16)
    sock.settimeout(0.5)
    print(f"[NETCONF-SIM] {name} listening on 127.0.0.1:{spec['port']}", flush=True)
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
    for name, spec in DEVICES.items():
        t = threading.Thread(target=serve_device, args=(name, spec, stop_evt), daemon=True)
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
