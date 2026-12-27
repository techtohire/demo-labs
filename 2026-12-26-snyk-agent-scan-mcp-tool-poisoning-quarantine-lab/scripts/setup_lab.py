#!/usr/bin/env python3
"""Configure IPs, Streamable-HTTP MCP servers (Clean & Poisoned), Air-Gapped Analysis Engine, Edge-Firewall API, and snyk-agent-scan v0.7.5."""
import json
import os
import pathlib
import subprocess
import sys
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get(
    "GNS3_PROJECT", "ag-demo-snyk-agent-scan-mcp-tool-poisoning-quarantine-lab"
)
FW_API_KEY = os.environ.get("FW_API_KEY", "mcp-quarantine-2026")
PORTABLE_PY_DIR = pathlib.Path(os.environ.get("PORTABLE_PY_DIR", "/opt/py312"))
AGENT_SCAN_SITE = pathlib.Path(
    os.environ.get("AGENT_SCAN_SITE", "/opt/agent-scan-venv/lib/python3.12/site-packages")
)

DEMO_ROOT = pathlib.Path(__file__).resolve().parent.parent
CONFIGS_DIR = DEMO_ROOT / "configs"


def api(method: str, path: str, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        f"{GNS3_SERVER}{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data else {},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read()
        return json.loads(raw.decode()) if raw else {}


def dexec(cid: str, cmd: str, check: bool = True) -> str:
    res = subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)
    if check and res.returncode != 0:
        raise RuntimeError(f"docker exec {cid} failed ({res.returncode}): {res.stderr or res.stdout}")
    return (res.stdout + res.stderr).strip()


def dcp(src: pathlib.Path, cid: str, dst: str):
    subprocess.run(["docker", "cp", str(src), f"{cid}:{dst}"], check=True)


def wait_port(cid: str, host: str, port: int, timeout: float = 15.0):
    code = (
        f"import socket,sys; s=socket.socket(); s.settimeout(1); "
        f"sys.exit(0 if s.connect_ex(({host!r},{port}))==0 else 1)"
    )
    deadline = time.time() + timeout
    while time.time() < deadline:
        r = subprocess.run(["docker", "exec", cid, "python3", "-c", code], capture_output=True)
        if r.returncode == 0:
            return
        time.sleep(0.4)
    raise RuntimeError(f"Timed out waiting for {host}:{port} on {cid}")


def main():
    projects = api("GET", "/v2/projects")
    proj = next((p for p in projects if p["name"] == PROJECT_NAME), None)
    if not proj:
        sys.exit(f"ERROR: Project {PROJECT_NAME} not found. Run build_gns3_lab.py first.")
    pid = proj["project_id"]
    nodes = {
        n["name"]: n["properties"].get("container_id")
        for n in api("GET", f"/v2/projects/{pid}/nodes")
        if n["node_type"] == "docker"
    }

    if not (PORTABLE_PY_DIR / "bin" / "python3").exists() or not AGENT_SCAN_SITE.exists():
        sys.exit(
            f"ERROR: Set PORTABLE_PY_DIR (portable Python 3.12) and AGENT_SCAN_SITE (snyk-agent-scan site-packages)."
        )

    # 1. Configure IPv4 addressing and routing
    ip_plan = {
        "Edge-Firewall": [
            "ip addr flush dev eth0; ip addr add 10.168.10.1/24 dev eth0; ip link set eth0 up",
            "ip addr flush dev eth1; ip addr add 10.168.20.1/24 dev eth1; ip link set eth1 up",
            "ip addr flush dev eth2; ip addr add 10.168.30.1/24 dev eth2; ip link set eth2 up",
            "sysctl -w net.ipv4.ip_forward=1 >/dev/null",
            "iptables-nft -F FORWARD; iptables-nft -P FORWARD ACCEPT",
        ],
        "AI-SecOps-Scanner": [
            "ip addr replace 10.168.10.10/24 dev eth0; ip link set eth0 up",
            "ip route replace default via 10.168.10.1",
            "mkdir -p /etc/agent-scan /opt",
        ],
        "Clean-MCP-Server": [
            "ip addr flush dev eth0; ip addr add 10.168.20.10/24 dev eth0; ip link set eth0 up",
            "ip route replace default via 10.168.20.1",
        ],
        "Poisoned-MCP-Server": [
            "ip addr flush dev eth0; ip addr add 10.168.20.20/24 dev eth0; ip link set eth0 up",
            "ip route replace default via 10.168.20.1",
        ],
        "Local-Analysis-Engine": [
            "ip addr flush dev eth0; ip addr add 10.168.30.10/24 dev eth0; ip link set eth0 up",
            "ip route replace default via 10.168.30.1",
        ],
    }
    for name, cmds in ip_plan.items():
        dexec(nodes[name], " && ".join(cmds))
    print("1. Configured IPv4 addressing and L3 routing across all 5 Docker nodes + DMZ-MCP-Switch.")

    # 2. Deploy portable Python 3.12 + snyk-agent-scan v0.7.5 site-packages onto AI-SecOps-Scanner (if not already present)
    has_py = subprocess.run(
        ["docker", "exec", nodes["AI-SecOps-Scanner"], "test", "-x", "/opt/py312/bin/python3"],
        capture_output=True,
    ).returncode == 0
    if not has_py:
        dcp(PORTABLE_PY_DIR, nodes["AI-SecOps-Scanner"], "/opt/py312")
    has_site = subprocess.run(
        ["docker", "exec", nodes["AI-SecOps-Scanner"], "test", "-d", "/opt/agent-scan-site/agent_scan"],
        capture_output=True,
    ).returncode == 0
    if not has_site:
        dcp(AGENT_SCAN_SITE, nodes["AI-SecOps-Scanner"], "/opt/agent-scan-site")

    dcp(CONFIGS_DIR / "mcp-fleet.json", nodes["AI-SecOps-Scanner"], "/etc/agent-scan/mcp-fleet.json")
    dcp(CONFIGS_DIR / "mcp-clean-only.json", nodes["AI-SecOps-Scanner"], "/etc/agent-scan/mcp-clean-only.json")
    dcp(CONFIGS_DIR / "mcp-http-server.py", nodes["Clean-MCP-Server"], "/usr/local/bin/mcp-http-server.py")
    dcp(CONFIGS_DIR / "mcp-http-server.py", nodes["Poisoned-MCP-Server"], "/usr/local/bin/mcp-http-server.py")
    dcp(CONFIGS_DIR / "local-analysis-engine.py", nodes["Local-Analysis-Engine"], "/usr/local/bin/local-analysis-engine.py")
    dcp(CONFIGS_DIR / "edge-firewall-quarantine.py", nodes["Edge-Firewall"], "/usr/local/bin/edge-firewall-quarantine.py")
    print("2. Deployed snyk-agent-scan v0.7.5, MCP servers, Local Analysis Engine, and Edge-Firewall Quarantine API.")

    # 3. Stop previous lab processes cleanly
    dexec(nodes["Clean-MCP-Server"], "pkill -9 -f '[m]cp-http-server.py' || true", check=False)
    dexec(nodes["Poisoned-MCP-Server"], "pkill -9 -f '[m]cp-http-server.py' || true", check=False)
    dexec(nodes["Local-Analysis-Engine"], "pkill -9 -f '[l]ocal-analysis-engine.py' || true", check=False)
    dexec(nodes["Edge-Firewall"], "pkill -9 -f '[e]dge-firewall-quarantine.py' || true", check=False)

    # 4. Start lab services
    dexec(nodes["Clean-MCP-Server"], "MCP_MODE=clean nohup python3 /usr/local/bin/mcp-http-server.py >/var/log/mcp.log 2>&1 &")
    dexec(nodes["Poisoned-MCP-Server"], "MCP_MODE=poisoned nohup python3 /usr/local/bin/mcp-http-server.py >/var/log/mcp.log 2>&1 &")
    dexec(nodes["Local-Analysis-Engine"], "nohup python3 /usr/local/bin/local-analysis-engine.py >/var/log/analysis.log 2>&1 &")
    dexec(nodes["Edge-Firewall"], f"FW_API_KEY='{FW_API_KEY}' nohup python3 /usr/local/bin/edge-firewall-quarantine.py >/var/log/fw-api.log 2>&1 &")

    wait_port(nodes["Clean-MCP-Server"], "127.0.0.1", 8080)
    wait_port(nodes["Poisoned-MCP-Server"], "127.0.0.1", 8080)
    wait_port(nodes["Local-Analysis-Engine"], "127.0.0.1", 8090)
    wait_port(nodes["Edge-Firewall"], "127.0.0.1", 9000)

    dexec(
        nodes["AI-SecOps-Scanner"],
        "cat <<'EOF' > /usr/local/bin/snyk-agent-scan\n"
        "#!/opt/py312/bin/python3\n"
        "import sys\n"
        "sys.path.insert(0, '/opt/agent-scan-site')\n"
        "from agent_scan.cli import main\n"
        "sys.exit(main())\n"
        "EOF\n"
        "chmod +x /usr/local/bin/snyk-agent-scan",
    )
    ver = dexec(nodes["AI-SecOps-Scanner"], "/usr/local/bin/snyk-agent-scan --version")
    print(f"3. All services listening; AI-SecOps-Scanner verified: {ver}")


if __name__ == "__main__":
    main()
