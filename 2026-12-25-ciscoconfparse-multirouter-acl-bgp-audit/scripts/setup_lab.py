#!/usr/bin/env python3
import os, json, time, subprocess, urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-ciscoconfparse-multirouter-acl-bgp-audit"
BASE_DIR = Path(__file__).resolve().parent.parent

def api(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(f"{GNS3_SERVER}/v2{path}", data=data, headers={"Content-Type": "application/json"} if data else {}, method=method)
    with urllib.request.urlopen(req, timeout=60) as r:
        raw = r.read()
        return json.loads(raw) if raw else {}

def dexec(cid, cmd):
    return subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True, check=True).stdout

def dcp(src, cid, dst):
    subprocess.run(["docker", "cp", str(src), f"{cid}:{dst}"], check=True)

def main():
    projs = api("GET", "/projects")
    pid = next(p["project_id"] for p in projs if p["name"] == PROJECT_NAME)
    api("POST", f"/projects/{pid}/nodes/start", {})
    time.sleep(4)
    nodes = api("GET", f"/projects/{pid}/nodes")
    cids = {n["name"]: n["properties"]["container_id"] for n in nodes if n.get("properties", {}).get("container_id") if n.get("properties", {}).get("container_id")}
    print("[setup] Started nodes:", {k: v[:12] for k, v in cids.items()})

    dexec(cids["CCP-Auditor"], (
        "if ! python3 -c 'import ciscoconfparse' 2>/dev/null; then "
        "ip route del default 2>/dev/null || true; "
        "ip link set eth1 up && udhcpc -i eth1 -n -q >/dev/null 2>&1 && "
        "apk add --no-cache openssh-client tcpdump py3-pip >/dev/null 2>&1 && "
        "pip3 install --no-cache-dir ciscoconfparse >/dev/null 2>&1; fi; "
        "ip addr flush dev eth1; ip link set eth1 down"
    ))
    for rname, oif in [("R1-Edge", "eth2"), ("R2-Core", "eth3"), ("R3-Branch", "eth2")]:
        dexec(cids[rname], (
            f"if ! which sshd >/dev/null 2>&1; then ip route del default 2>/dev/null || true; "
            f"ip link set {oif} up && udhcpc -i {oif} -n -q >/dev/null 2>&1 && "
            f"apk add --no-cache openssh-server >/dev/null 2>&1; fi; "
            f"ip addr flush dev {oif}; ip link set {oif} down"
        ))

    dexec(cids["CCP-Auditor"], "mkdir -p /root/.ssh && chmod 700 /root/.ssh && [ -f /root/.ssh/id_ed25519 ] || ssh-keygen -t ed25519 -N '' -f /root/.ssh/id_ed25519 >/dev/null")
    pub = dexec(cids["CCP-Auditor"], "cat /root/.ssh/id_ed25519.pub").strip()

    for rname, mip in [("R1-Edge", "10.130.99.11/24"), ("R2-Core", "10.130.99.12/24"), ("R3-Branch", "10.130.99.13/24")]:
        cid = cids[rname]
        dexec(cid, (
            f"ip addr flush dev eth0; ip addr add {mip} dev eth0; ip link set eth0 up; "
            f"mkdir -p /root/.ssh && chmod 700 /root/.ssh && "
            f"echo {json.dumps(pub)} > /root/.ssh/authorized_keys && chmod 600 /root/.ssh/authorized_keys && "
            f"ssh-keygen -A >/dev/null 2>&1; "
            f"sed -i 's/^#PermitRootLogin.*/PermitRootLogin prohibit-password/' /etc/ssh/sshd_config; "
            f"grep -q '^PermitRootLogin' /etc/ssh/sshd_config || echo 'PermitRootLogin prohibit-password' >> /etc/ssh/sshd_config; "
            f"passwd -u root 2>/dev/null || echo 'root:labpass' | chpasswd; "
            f"pgrep sshd >/dev/null 2>&1 || /usr/sbin/sshd; "
            f"pgrep bgpd >/dev/null 2>&1 || /usr/lib/frr/bgpd -d -F traditional -A 127.0.0.1"
        ))

    dexec(cids["CCP-Auditor"], "ip addr flush dev eth0; ip addr add 10.130.99.10/24 dev eth0; ip link set eth0 up")
    dexec(cids["R1-Edge"], "ip addr flush dev eth1; ip addr add 10.130.12.1/30 dev eth1; ip link set eth1 up; ip addr replace 10.255.130.1/32 dev lo; sysctl -w net.ipv4.ip_forward=1 >/dev/null")
    dexec(cids["R2-Core"], "ip addr flush dev eth1; ip addr add 10.130.12.2/30 dev eth1; ip link set eth1 up; ip addr flush dev eth2; ip addr add 10.130.23.1/30 dev eth2; ip link set eth2 up; ip addr replace 10.255.130.2/32 dev lo; sysctl -w net.ipv4.ip_forward=1 >/dev/null")
    dexec(cids["R3-Branch"], "ip addr flush dev eth1; ip addr add 10.130.23.2/30 dev eth1; ip link set eth1 up; ip addr replace 10.255.130.3/32 dev lo; sysctl -w net.ipv4.ip_forward=1 >/dev/null")

    time.sleep(2)
    for rname, fn in [("R1-Edge", "r1-frr.conf"), ("R2-Core", "r2-frr.conf"), ("R3-Branch", "r3-frr.conf")]:
        dcp(BASE_DIR / "configs" / fn, cids[rname], f"/tmp/{fn}")
        dexec(cids[rname], f"vtysh -f /tmp/{fn}")

    dcp(BASE_DIR / "configs/ciscoconfparse-auditor.py", cids["CCP-Auditor"], "/usr/local/bin/ciscoconfparse-auditor.py")
    dexec(cids["CCP-Auditor"], "chmod +x /usr/local/bin/ciscoconfparse-auditor.py")

    for _ in range(25):
        rt = dexec(cids["R1-Edge"], "ip route show 10.255.130.3/32")
        if "10.130.12.2" in rt:
            break
        time.sleep(1)
    ver = dexec(cids["CCP-Auditor"], 'python3 -c "import ciscoconfparse; print(getattr(ciscoconfparse, \'__version__\', \'installed\'))"').strip()
    print(f"[setup] 3-Router FRR eBGP + Ed25519 SSH + ciscoconfparse {ver} live!")

if __name__ == "__main__":
    main()
