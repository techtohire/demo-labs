#!/usr/bin/env python3
"""scripts/setup_lab.py — Provisions Chisel v1.13.1, SSH key fingerprint pinning, regex ACLs, and air-gap teardown."""
import json
import os
import re
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-chisel-ssh-http-reverse-tunnel-acl")
DEMO_DIR = Path(__file__).resolve().parent.parent
CHISEL_URL = "https://github.com/jpillora/chisel/releases/download/v1.13.1/chisel_1.13.1_linux_amd64.gz"


def api(method: str, path: str, payload: dict | None = None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        f"{GNS3_SERVER}{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data else {},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read()
        return json.loads(raw) if raw else {}


def dexec(cid: str, cmd: str, check: bool = True) -> str:
    res = subprocess.run(["docker", "exec", cid, "sh", "-lc", cmd], capture_output=True, text=True)
    if check and res.returncode != 0:
        raise RuntimeError(f"docker exec {cid[:12]} failed ({res.returncode}): {res.stderr.strip() or res.stdout.strip()}")
    return (res.stdout + res.stderr).strip()


def dcp(src: Path, cid: str, dst: str):
    subprocess.run(["docker", "cp", str(src), f"{cid}:{dst}"], check=True)


def provision_pkgs(cid: str, oob_iface: str, sentinel: str, pkgs: str):
    chk = subprocess.run(["docker", "exec", cid, "sh", "-lc", f"command -v {sentinel}"], capture_output=True)
    if chk.returncode == 0:
        return
    dexec(cid, f"ip link set {oob_iface} up && udhcpc -i {oob_iface} -n -q -t 10 >/dev/null 2>&1 || true")
    dexec(cid, "echo 'nameserver 1.1.1.1' > /etc/resolv.conf")
    dexec(cid, f"apk add --no-cache {pkgs} >/dev/null")


def provision_chisel(cid: str, oob_iface: str):
    chk = subprocess.run(["docker", "exec", cid, "sh", "-lc", "test -x /usr/local/bin/chisel"], capture_output=True)
    if chk.returncode == 0:
        return
    provision_pkgs(cid, oob_iface, "curl", "curl")
    dexec(cid, f"ip link set {oob_iface} up && udhcpc -i {oob_iface} -n -q -t 10 >/dev/null 2>&1 || true")
    dexec(cid, "echo 'nameserver 1.1.1.1' > /etc/resolv.conf")
    dexec(cid, f"curl -fsSL '{CHISEL_URL}' | gunzip > /usr/local/bin/chisel && chmod +x /usr/local/bin/chisel")


def main():
    projs = [p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise RuntimeError(f"Project {PROJECT_NAME} not found. Run scripts/build_gns3_lab.py first.")
    pid = projs[0]["project_id"]
    api("POST", f"/v2/projects/{pid}/open")
    api("POST", f"/v2/projects/{pid}/nodes/start")
    time.sleep(3)

    nodes = {n["name"]: n for n in api("GET", f"/v2/projects/{pid}/nodes")}
    cids = {k: nodes[k]["properties"]["container_id"] for k in ("Private-App-Agent", "Edge-FRR-FW", "DMZ-Chisel-Edge", "WAN-Client")}
    print("[setup] Nodes started:", {k: v[:12] for k, v in cids.items()})

    # 1. Provision packages & Chisel v1.13.1 binary via temporary OOB NAT
    provision_pkgs(cids["Edge-FRR-FW"], "eth3", "tcpdump", "tcpdump curl")
    provision_pkgs(cids["WAN-Client"], "eth1", "curl", "curl")
    provision_chisel(cids["DMZ-Chisel-Edge"], "eth1")
    provision_chisel(cids["Private-App-Agent"], "eth1")
    print("[setup] Chisel v1.13.1, curl, and tcpdump provisioned cleanly.")

    # 2. Tear down temporary OOB interfaces so lab runs strictly air-gapped
    dexec(cids["Edge-FRR-FW"], "ip link set eth3 down; ip addr flush dev eth3")
    dexec(cids["DMZ-Chisel-Edge"], "ip link set eth1 down; ip addr flush dev eth1")
    dexec(cids["Private-App-Agent"], "ip link set eth1 down; ip addr flush dev eth1")
    dexec(cids["WAN-Client"], "ip link set eth1 down; ip addr flush dev eth1")

    # 3. Configure routed lab IPs & default gateways
    dexec(
        cids["Edge-FRR-FW"],
        "ip addr flush dev eth0; ip addr flush dev eth1; ip addr flush dev eth2; "
        "ip addr add 10.62.10.1/24 dev eth0 && ip link set eth0 up && "
        "ip addr add 172.16.62.1/24 dev eth1 && ip link set eth1 up && "
        "ip addr add 10.62.30.1/24 dev eth2 && ip link set eth2 up",
    )
    dexec(
        cids["Private-App-Agent"],
        "ip addr flush dev eth0; ip addr add 10.62.10.10/24 dev eth0 && ip link set eth0 up && "
        "ip route replace default via 10.62.10.1",
    )
    dexec(
        cids["DMZ-Chisel-Edge"],
        "ip addr flush dev eth0; ip addr add 172.16.62.10/24 dev eth0 && ip link set eth0 up && "
        "ip route replace default via 172.16.62.1",
    )
    dexec(
        cids["WAN-Client"],
        "ip addr flush dev eth0; ip addr add 10.62.30.10/24 dev eth0 && ip link set eth0 up && "
        "ip route replace default via 10.62.30.1",
    )

    # 4. Apply Edge-FRR-FW zero-inbound firewall policy
    dcp(DEMO_DIR / "configs" / "edge-firewall.sh", cids["Edge-FRR-FW"], "/etc/edge-firewall.sh")
    dexec(cids["Edge-FRR-FW"], "chmod +x /etc/edge-firewall.sh && /etc/edge-firewall.sh")

    # 5. Start loopback-only sensitive app on Private-App-Agent (127.0.0.1:8080 ONLY!)
    dexec(cids["Private-App-Agent"], "pkill -f '[i]nternal_app.py' || true")
    dexec(
        cids["Private-App-Agent"],
        "cat <<'EOF' > /tmp/internal_app.py\n"
        "from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler\n"
        "class H(BaseHTTPRequestHandler):\n"
        "    def do_GET(self):\n"
        "        body = b'CHISEL_LOOPBACK_ONLY_APP_61\\n'\n"
        "        self.send_response(200); self.send_header('Content-Length', str(len(body))); self.end_headers(); self.wfile.write(body)\n"
        "    def log_message(self, *a): pass\n"
        "ThreadingHTTPServer(('127.0.0.1', 8080), H).serve_forever()\n"
        "EOF\n"
        "nohup python3 /tmp/internal_app.py >/dev/null 2>&1 </dev/null &",
    )

    # 6. Start hardened Chisel server on DMZ-Chisel-Edge with --authfile & persistent --keygen
    dexec(cids["DMZ-Chisel-Edge"], "mkdir -p /etc/chisel && pkill -x chisel || true")
    dcp(DEMO_DIR / "configs" / "users.json", cids["DMZ-Chisel-Edge"], "/etc/chisel/users.json")
    dexec(cids["DMZ-Chisel-Edge"], "test -f /etc/chisel/server.key || /usr/local/bin/chisel server --keygen /etc/chisel/server.key")
    dexec(
        cids["DMZ-Chisel-Edge"],
        "nohup /usr/local/bin/chisel server --host 172.16.62.10 --port 8000 --reverse "
        "--authfile /etc/chisel/users.json --keyfile /etc/chisel/server.key -v >/var/log/chisel-server.log 2>&1 </dev/null &",
    )
    time.sleep(2)
    srv_log = dexec(cids["DMZ-Chisel-Edge"], "cat /var/log/chisel-server.log")
    m = re.search(r"Fingerprint\s+([A-Za-z0-9+/=:_-]+)", srv_log)
    if not m:
        raise RuntimeError(f"Could not parse Chisel server fingerprint from log:\n{srv_log}")
    fp = m.group(1)
    dexec(cids["Private-App-Agent"], f"mkdir -p /etc/chisel && printf '%s\\n' '{fp}' > /etc/chisel/server.fp")

    # 7. Start authenticated & fingerprint-pinned Chisel client on Private-App-Agent
    dexec(cids["Private-App-Agent"], "pkill -x chisel || true")
    dexec(
        cids["Private-App-Agent"],
        f"nohup /usr/local/bin/chisel client --auth 'agent-app:ChiselLabSecret61!' --fingerprint '{fp}' "
        "http://172.16.62.10:8000 R:0.0.0.0:18080:127.0.0.1:8080 >/var/log/chisel-client.log 2>&1 </dev/null &",
    )
    time.sleep(2)

    ver = dexec(cids["DMZ-Chisel-Edge"], "/usr/local/bin/chisel --version")
    print(f"[setup] Chisel v{ver} reverse tunnel active (fp={fp[:16]}...) & air-gapped!")


if __name__ == "__main__":
    main()
