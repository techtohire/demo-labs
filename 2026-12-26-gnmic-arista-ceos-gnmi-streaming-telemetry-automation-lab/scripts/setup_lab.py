#!/usr/bin/env python3
"""Configure OOB gNMI Firewall, Real Arista cEOS 4.37.0F gNMI servers (:6030), openconfig/gnmic v0.50.0, and Prometheus v3.17.0."""
import json
import os
import pathlib
import subprocess
import sys
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get(
    "GNS3_PROJECT", "ag-demo-gnmic-arista-ceos-gnmi-streaming-telemetry-automation-lab"
)
GNMIC_BIN = pathlib.Path(os.environ.get("GNMIC_BIN", "/usr/local/bin/gnmic"))
PROM_BIN = pathlib.Path(os.environ.get("PROM_BIN", "/usr/local/bin/prometheus"))
CEOS_PASSWORD = os.environ.get("CEOS_PASSWORD", "admin")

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


def wait_port(cid: str, host: str, port: int, timeout: float = 25.0):
    code = (
        f"import socket,sys; s=socket.socket(); s.settimeout(1); "
        f"sys.exit(0 if s.connect_ex(({host!r},{port}))==0 else 1)"
    )
    deadline = time.time() + timeout
    while time.time() < deadline:
        if subprocess.run(["docker", "exec", cid, "python3", "-c", code], capture_output=True).returncode == 0:
            return
        time.sleep(0.5)
    raise RuntimeError(f"Timed out waiting for {host}:{port} on {cid}")


def wait_ceos_ready(cid: str, name: str, timeout: float = 120.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        r = subprocess.run(["docker", "exec", cid, "Cli", "-p", "15", "-c", "show version"], capture_output=True, text=True)
        if r.returncode == 0 and "cEOSLab" in r.stdout:
            # Also confirm Ethernet1 is present in Sysdb
            r2 = subprocess.run(["docker", "exec", cid, "Cli", "-p", "15", "-c", "show interfaces status"], capture_output=True, text=True)
            if "Et1" in r2.stdout:
                return
        time.sleep(2.0)
    raise RuntimeError(f"Timed out waiting for Arista cEOS {name} Sysdb/Ethernet1")


def apply_ceos_cfg(cid: str, name: str, cfg_path: pathlib.Path):
    lines = ["configure terminal"] + [ln.rstrip() for ln in cfg_path.read_text().splitlines() if ln.strip()]
    payload = "\n".join(lines) + "\nwrite memory\n"
    res = subprocess.run(["docker", "exec", "-i", cid, "Cli", "-p", "15"], input=payload, capture_output=True, text=True)
    if res.returncode != 0 or "% Invalid" in res.stdout:
        raise RuntimeError(f"Cli failed on {name}:\n{res.stdout}\n{res.stderr}")


def main():
    if not GNMIC_BIN.exists() or not PROM_BIN.exists():
        sys.exit("ERROR: Set GNMIC_BIN and PROM_BIN pointing to gnmic v0.50.0 and prometheus v3.17.0.")

    proj = next((p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME), None)
    if not proj:
        sys.exit(f"ERROR: Project {PROJECT_NAME} not found. Run build_gns3_lab.py first.")
    pid = proj["project_id"]
    nodes = {n["name"]: n["properties"].get("container_id") for n in api("GET", f"/v2/projects/{pid}/nodes")}

    # 1. Configure FRR OOB LAN, Prometheus-TSDB & Mgmt-Firewall-FRR (ONLY .10.10 allowed to cEOS gNMI :6030!)
    ip_plan = {
        "gNMIc-Automation-Hub": [
            "ip addr flush dev eth0; ip addr add 10.179.10.10/24 dev eth0; ip link set eth0 up",
            "ip route replace default via 10.179.10.1",
            "mkdir -p /etc/gnmic",
        ],
        "Prometheus-TSDB": [
            "ip addr flush dev eth0; ip addr add 10.179.10.20/24 dev eth0; ip link set eth0 up",
            "ip route replace default via 10.179.10.1",
            "mkdir -p /etc/prometheus /var/lib/prometheus",
        ],
        "Mgmt-Firewall-FRR": [
            "ip addr flush dev eth0; ip addr add 10.179.10.1/24 dev eth0; ip link set eth0 up",
            "ip addr flush dev eth1; ip addr add 10.179.20.1/24 dev eth1; ip link set eth1 up",
            "sysctl -w net.ipv4.ip_forward=1 >/dev/null",
            "iptables-nft -F FORWARD",
            "iptables-nft -P FORWARD ACCEPT",
            "iptables-nft -A FORWARD -s 10.179.10.10 -d 10.179.20.0/24 -p tcp --dport 6030 -j ACCEPT",
            "iptables-nft -A FORWARD -s 10.179.10.0/24 -d 10.179.20.0/24 -p tcp --dport 6030 -j DROP",
        ],
    }
    for name, cmds in ip_plan.items():
        dexec(nodes[name], " && ".join(cmds))
    print("1. Configured OOB Automation LAN and Mgmt-Firewall-FRR (only gNMIc-Automation-Hub permitted to :6030).")

    # 2. Wait for both real Arista cEOS 4.37.0F containers to finish Sysdb boot, then apply configs
    for cname, cfgfile in [("cEOS-Leaf1", "ceos-leaf1.cfg"), ("cEOS-Leaf2", "ceos-leaf2.cfg")]:
        wait_ceos_ready(nodes[cname], cname)
        apply_ceos_cfg(nodes[cname], cname, CONFIGS_DIR / cfgfile)
        print(f"2. Configured real Arista cEOS 4.37.0F {cname} (Management0, Ethernet1, native gNMI :6030).")

    # Wait until cEOS gNMI ports are listening from gNMIc-Automation-Hub
    wait_port(nodes["gNMIc-Automation-Hub"], "10.179.20.11", 6030, timeout=45.0)
    wait_port(nodes["gNMIc-Automation-Hub"], "10.179.20.12", 6030, timeout=45.0)

    # 3. Deploy openconfig/gnmic v0.50.0 & Prometheus v3.17.0
    hub = nodes["gNMIc-Automation-Hub"]
    if subprocess.run(["docker", "exec", hub, "test", "-x", "/usr/local/bin/gnmic"], capture_output=True).returncode != 0:
        dcp(GNMIC_BIN, hub, "/usr/local/bin/gnmic")
        dexec(hub, "chmod +x /usr/local/bin/gnmic")
    sub_cfg = (CONFIGS_DIR / "gnmic-subscribe.yaml").read_text().replace("${CEOS_PASSWORD}", CEOS_PASSWORD)
    dexec(hub, f"cat <<'EOF' > /etc/gnmic/subscribe.yaml\n{sub_cfg}\nEOF")

    prom = nodes["Prometheus-TSDB"]
    if subprocess.run(["docker", "exec", prom, "test", "-x", "/usr/local/bin/prometheus"], capture_output=True).returncode != 0:
        dcp(PROM_BIN, prom, "/usr/local/bin/prometheus")
        dexec(prom, "chmod +x /usr/local/bin/prometheus")
    dcp(CONFIGS_DIR / "prometheus.yml", prom, "/etc/prometheus/prometheus.yml")

    # 4. Launch gnmic subscribe (:9804 Prometheus output) & Prometheus TSDB (:9090)
    dexec(hub, "killall -9 gnmic 2>/dev/null || true", check=False)
    dexec(prom, "killall -9 prometheus 2>/dev/null || true", check=False)
    time.sleep(0.5)
    dexec(prom, "rm -rf /var/lib/prometheus/*")

    dexec(hub, "nohup /usr/local/bin/gnmic --config /etc/gnmic/subscribe.yaml subscribe >/var/log/gnmic-sub.log 2>&1 &")
    dexec(
        prom,
        "nohup /usr/local/bin/prometheus --config.file=/etc/prometheus/prometheus.yml "
        "--storage.tsdb.path=/var/lib/prometheus --web.listen-address=0.0.0.0:9090 >/var/log/prometheus.log 2>&1 &",
    )
    wait_port(hub, "127.0.0.1", 9804)
    wait_port(prom, "127.0.0.1", 9090)
    print("3. Launched openconfig/gnmic v0.50.0 streaming telemetry exporter (:9804) and Prometheus TSDB (:9090).")


if __name__ == "__main__":
    main()
