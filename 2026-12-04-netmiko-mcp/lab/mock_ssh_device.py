#!/usr/bin/env python3
"""Mock Cisco IOS SSH device for the lab (loopback only, synthetic).
Emulates just enough of an IOS CLI over SSH for Netmiko to drive it:
prompt handling, terminal length/width no-ops, and canned 'show' output.
NO real device, NO real network. RFC5737 documentation addresses only.

Usage: mock_ssh_device.py <hostname> <port>
"""
import socket, sys, threading, paramiko

HOST_KEY = paramiko.RSAKey.generate(2048)

# ---- synthetic topology ----------------------------------------------------
# DC1 LAN     : 198.51.100.0/24   (loopback/core 198.51.100.1)
# BRANCH2 LAN : 203.0.113.0/24
# WAN branch2<->dc1 : 192.0.2.0/30  (branch2 Gi0/1 .2, dc1 Gi0/1 .1), OSPF area 0
# FAULT: branch2 Gi0/1 (the WAN uplink to DC) is administratively shut down,
#        so OSPF is down and branch2 has no route to the DC LAN 198.51.100.0/24.

OUTPUTS = {
 "branch2": {
  "show ip interface brief": (
    "Interface              IP-Address      OK? Method Status                Protocol\n"
    "GigabitEthernet0/0     203.0.113.1     YES NVRAM  up                    up      \n"
    "GigabitEthernet0/1     192.0.2.2       YES NVRAM  administratively down down    \n"
    "Loopback0              203.0.113.254   YES NVRAM  up                    up      "
  ),
  "show ip route": (
    "Codes: L - local, C - connected, S - static, O - OSPF\n"
    "\n"
    "Gateway of last resort is not set\n"
    "\n"
    "      203.0.113.0/24 is variably subnetted, 3 subnets, 2 masks\n"
    "C        203.0.113.0/24 is directly connected, GigabitEthernet0/0\n"
    "L        203.0.113.1/32 is directly connected, GigabitEthernet0/0\n"
    "L        203.0.113.254/32 is directly connected, Loopback0"
  ),
  "show ip ospf neighbor": (
    "\n"   # no neighbors - OSPF is down because the uplink is shut
  ),
  "show running-config interface GigabitEthernet0/1": (
    "Building configuration...\n"
    "\n"
    "Current configuration : 112 bytes\n"
    "!\n"
    "interface GigabitEthernet0/1\n"
    " description WAN-UPLINK-TO-DC1\n"
    " ip address 192.0.2.2 255.255.255.252\n"
    " ip ospf 1 area 0\n"
    " shutdown\n"
    "end"
  ),
  "show ip ospf interface brief": (
    "Interface    PID   Area    IP Address/Mask    Cost  State Nbrs F/C\n"
    "Gi0/1        1     0       192.0.2.2/30       1     DOWN  0/0"
  ),
 },
 "dc1": {
  "show ip interface brief": (
    "Interface              IP-Address      OK? Method Status                Protocol\n"
    "GigabitEthernet0/0     198.51.100.254  YES NVRAM  up                    up      \n"
    "GigabitEthernet0/1     192.0.2.1       YES NVRAM  up                    up      \n"
    "Loopback0              198.51.100.1    YES NVRAM  up                    up      "
  ),
  "show ip ospf neighbor": (
    "\n"   # dc1 sees no neighbor either, because branch2 uplink is down
  ),
  "show ip ospf interface brief": (
    "Interface    PID   Area    IP Address/Mask    Cost  State Nbrs F/C\n"
    "Gi0/1        1     0       192.0.2.1/30       1     WAIT  0/0"
  ),
  "show running-config interface GigabitEthernet0/1": (
    "Building configuration...\n"
    "\n"
    "Current configuration : 101 bytes\n"
    "!\n"
    "interface GigabitEthernet0/1\n"
    " description WAN-UPLINK-TO-BRANCH2\n"
    " ip address 192.0.2.1 255.255.255.252\n"
    " ip ospf 1 area 0\n"
    "end"
  ),
  "show ip route": (
    "Codes: L - local, C - connected, S - static, O - OSPF\n"
    "\n"
    "Gateway of last resort is not set\n"
    "\n"
    "      198.51.100.0/24 is variably subnetted, 3 subnets, 2 masks\n"
    "C        198.51.100.0/24 is directly connected, GigabitEthernet0/0\n"
    "L        198.51.100.254/32 is directly connected, GigabitEthernet0/0\n"
    "L        198.51.100.1/32 is directly connected, Loopback0\n"
    "      192.0.2.0/30 is subnetted, 1 subnets\n"
    "C        192.0.2.0/30 is directly connected, GigabitEthernet0/1"
  ),
 },
}

def canned(host, cmd):
    cmd = cmd.strip()
    # terminal setup commands produce no output (just the prompt)
    if cmd.startswith("terminal ") or cmd == "":
        return ""
    table = OUTPUTS.get(host, {})
    if cmd in table:
        return table[cmd]
    return f"% Invalid input / no mock output for: {cmd}"

class Server(paramiko.ServerInterface):
    def check_auth_password(self, u, p): return paramiko.AUTH_SUCCESSFUL
    def check_channel_request(self, kind, cid):
        return paramiko.OPEN_SUCCEEDED if kind == "session" else paramiko.OPEN_FAILED_ADMINISTRATIVELY_PROHIBITED
    def check_channel_pty_request(self, *a, **k): return True
    def check_channel_shell_request(self, ch): return True
    def get_allowed_auths(self, u): return "password"

def handle(client, host):
    t = paramiko.Transport(client)
    t.add_server_key(HOST_KEY)
    srv = Server()
    try:
        t.start_server(server=srv)
    except Exception:
        return
    chan = t.accept(20)
    if chan is None:
        return
    prompt = f"{host}#"
    chan.send(f"\r\n{prompt}")
    buf = ""
    while True:
        data = chan.recv(4096)
        if not data:
            break
        text = data.decode("utf-8", "ignore")
        for ch in text:
            if ch in ("\r", "\n"):
                cmd = buf.strip(); buf = ""
                chan.send("\r\n")            # move past the echoed line
                out = canned(host, cmd)
                if out:
                    chan.send(out.replace("\n", "\r\n") + "\r\n")
                chan.send(prompt)            # re-display prompt
            else:
                buf += ch
                chan.send(ch)                # echo typed char
    try: chan.close()
    except Exception: pass

def main():
    host = sys.argv[1]; port = int(sys.argv[2])
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(("127.0.0.1", port)); s.listen(10)
    sys.stderr.write(f"mock {host} listening on 127.0.0.1:{port}\n"); sys.stderr.flush()
    while True:
        client, _ = s.accept()
        threading.Thread(target=handle, args=(client, host), daemon=True).start()

if __name__ == "__main__":
    main()
