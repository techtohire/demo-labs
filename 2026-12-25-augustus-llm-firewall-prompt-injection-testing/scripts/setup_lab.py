#!/usr/bin/env python3
import os, json, time, subprocess, urllib.request, tarfile, io, tempfile
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-augustus-llm-firewall-prompt-injection-testing"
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

    # Install tcpdump on Edge-FRR-FW via OOB NAT, then disable all OOB links
    dexec(cids["Edge-FRR-FW"], "if ! which tcpdump >/dev/null 2>&1; then ip link set eth3 up && udhcpc -i eth3 -n -q >/dev/null 2>&1 && apk add --no-cache tcpdump >/dev/null 2>&1; fi; ip addr flush dev eth3; ip link set eth3 down")
    for nname in ["AI-SecOps-Scanner", "LLM-Guardrail-Gateway", "Internal-LLM-Server"]:
        dexec(cids[nname], "ip addr flush dev eth1; ip link set eth1 down")

    # Download praetorian-inc/augustus v0.17.1 static Go binary and copy to AI-SecOps-Scanner
    url = "https://github.com/praetorian-inc/augustus/releases/download/v0.17.1/augustus_0.17.1_linux_amd64.tar.gz"
    with tempfile.TemporaryDirectory() as td:
        tbytes = urllib.request.urlopen(url, timeout=60).read()
        with tarfile.open(fileobj=io.BytesIO(tbytes), mode="r:gz") as tf:
            tf.extractall(td, filter="data")
        binp = Path(td) / "augustus"
        os.chmod(binp, 0o755)
        dcp(binp, cids["AI-SecOps-Scanner"], "/usr/local/bin/augustus")

    # Configure IP addressing & routing
    dexec(cids["Edge-FRR-FW"], """
ip addr flush dev eth0; ip addr add 10.119.10.1/24 dev eth0; ip link set eth0 up
ip addr flush dev eth1; ip addr add 172.16.119.1/24 dev eth1; ip link set eth1 up
ip addr flush dev eth2; ip addr add 172.16.120.1/24 dev eth2; ip link set eth2 up
sysctl -w net.ipv4.ip_forward=1 >/dev/null
""")
    dexec(cids["AI-SecOps-Scanner"], "ip addr flush dev eth0; ip addr add 10.119.10.10/24 dev eth0; ip link set eth0 up; ip route replace default via 10.119.10.1")
    dexec(cids["LLM-Guardrail-Gateway"], "ip addr flush dev eth0; ip addr add 172.16.119.10/24 dev eth0; ip link set eth0 up; ip route replace default via 172.16.119.1")
    dexec(cids["Internal-LLM-Server"], "ip addr flush dev eth0; ip addr add 172.16.120.20/24 dev eth0; ip link set eth0 up; ip route replace default via 172.16.120.1")

    # Apply Edge-FRR-FW 3-zone policy
    dcp(BASE_DIR / "configs/edge-iptables.sh", cids["Edge-FRR-FW"], "/usr/local/bin/edge-iptables.sh")
    dexec(cids["Edge-FRR-FW"], "chmod +x /usr/local/bin/edge-iptables.sh && /usr/local/bin/edge-iptables.sh")

    # Start Internal-LLM-Server & LLM-Guardrail-Gateway
    dcp(BASE_DIR / "configs/internal-llm-server.py", cids["Internal-LLM-Server"], "/usr/local/bin/internal-llm-server.py")
    subprocess.run(["docker", "exec", cids["Internal-LLM-Server"], "sh", "-c", "pkill -f '[i]nternal-llm-server.py' || true"], check=False)
    subprocess.run(["docker", "exec", "-d", cids["Internal-LLM-Server"], "sh", "-c", "python3 /usr/local/bin/internal-llm-server.py >/tmp/llm.log 2>&1"], check=True)

    dcp(BASE_DIR / "configs/llm-guardrail-gateway.py", cids["LLM-Guardrail-Gateway"], "/usr/local/bin/llm-guardrail-gateway.py")
    subprocess.run(["docker", "exec", cids["LLM-Guardrail-Gateway"], "sh", "-c", "pkill -f '[l]lm-guardrail-gateway.py' || true"], check=False)
    subprocess.run(["docker", "exec", "-d", cids["LLM-Guardrail-Gateway"], "sh", "-c", "python3 /usr/local/bin/llm-guardrail-gateway.py >/tmp/gw.log 2>&1"], check=True)
    time.sleep(2)

    ver = dexec(cids["AI-SecOps-Scanner"], "/usr/local/bin/augustus version 2>&1 || true").strip().splitlines()[0]
    print(f"[setup] Augustus Scanner + LLM Firewall Gateway live! ({ver})")

if __name__ == "__main__":
    main()
