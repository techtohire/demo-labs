"""DISCLOSED LAB: two simulated IOS-style switches (core-sw-1, core-sw-2) on the
loopback interface. The CAB auditor agent connects here over 127.0.0.1 to APPLY the
approved config and read SHOW output + a policy compliance check. All synthetic; no
real devices; RFC5737/TEST-NET addressing only."""
import socket, sys, threading, json
sys.path.insert(0, __file__.rsplit("/",2)[0])
from lab import devices as D

DEVS = {
    "core-sw-1": D.base_device("core-sw-1", "198.51.100.11"),
    "core-sw-2": D.base_device("core-sw-2", "198.51.100.12"),
}
LOCK = threading.Lock()

def handle(conn):
    data = b""
    conn.settimeout(5)
    try:
        while b"---END---" not in data:
            chunk = conn.recv(4096)
            if not chunk: break
            data += chunk
    except socket.timeout:
        pass
    text = data.decode(errors="replace").split("---END---")[0]
    lines = text.splitlines()
    if not lines:
        conn.sendall(b'{"error":"empty"}'); conn.close(); return
    cmd = lines[0].strip().split()
    resp = {}
    with LOCK:
        if cmd and cmd[0].upper() == "APPLY" and len(cmd) >= 2 and cmd[1] in DEVS:
            dev = DEVS[cmd[1]]
            applylog = D.apply_config(dev, "\n".join(lines[1:]))
            ok, checks = D.compliance(dev)
            resp = {"device": cmd[1], "apply_log": applylog,
                    "show_vlan_brief": D.show_vlan_brief(dev),
                    "show_ip_access_lists": D.show_acls(dev),
                    "compliance_ok": ok,
                    "compliance_checks": [{"pass": c[0], "check": c[1]} for c in checks]}
        elif cmd and cmd[0].upper() == "SHOW" and len(cmd) >= 2 and cmd[1] in DEVS:
            dev = DEVS[cmd[1]]
            resp = {"device": cmd[1], "show_vlan_brief": D.show_vlan_brief(dev),
                    "show_ip_access_lists": D.show_acls(dev)}
        else:
            resp = {"error": f"bad command: {lines[0][:60]}"}
    conn.sendall(json.dumps(resp).encode()); conn.close()

if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 9191
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(("127.0.0.1", port)); srv.listen(8)
    print(f"devsim on 127.0.0.1:{port} devices={list(DEVS)}", flush=True)
    while True:
        c, _ = srv.accept(); threading.Thread(target=handle, args=(c,), daemon=True).start()
