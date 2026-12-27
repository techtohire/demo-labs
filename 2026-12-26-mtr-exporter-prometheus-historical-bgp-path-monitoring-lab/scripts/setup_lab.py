#!/usr/bin/env python3
"""Configure Dual-Path FRR eBGP (4 ASNs), Alpine mtr 0.95, mgumz/mtr-exporter v0.7.0, and Prometheus v3.17.0."""
import json
import os
import pathlib
import subprocess
import sys
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get(
    "GNS3_PROJECT", "ag-demo-mtr-exporter-prometheus-historical-bgp-path-monitoring-lab"
)
MTR_PROM_DIR = pathlib.Path(os.environ.get("MTR_PROM_DIR", "/usr/local/bin"))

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


def wait_port(cid: str, host: str, port: int, timeout: float = 20.0):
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


def apply_frr_bgp(cid: str, conf_file: pathlib.Path):
    dcp(conf_file, cid, "/tmp/bgp-lab.conf")
    dexec(cid, "awk 'NF && $1!=\"!\" {print}' /tmp/bgp-lab.conf | (echo 'conf t'; cat; echo 'end') | vtysh >/dev/null")


def main():
    projects = api("GET", "/v2/projects")
    proj = next((p for p in projects if p["name"] == PROJECT_NAME), None)
    if not proj:
        sys.exit(f"ERROR: Project {PROJECT_NAME} not found. Run build_gns3_lab.py first.")
    pid = proj["project_id"]
    nodes = {n["name"]: n["properties"]["container_id"] for n in api("GET", f"/v2/projects/{pid}/nodes")}

    mtr_exp_bin = MTR_PROM_DIR / "mtr-exporter-0.7.0.linux.amd64"
    prom_bin = MTR_PROM_DIR / "prometheus-3.17.0.linux-amd64" / "prometheus"
    alpine_mtr = MTR_PROM_DIR / "alpine-mtr"
    if not mtr_exp_bin.exists() or not prom_bin.exists() or not alpine_mtr.exists():
        sys.exit(
            f"ERROR: Required binaries not found in {MTR_PROM_DIR}. "
            "Set MTR_PROM_DIR containing mtr-exporter-0.7.0.linux.amd64, prometheus-3.17.0.linux-amd64/prometheus, and alpine-mtr/."
        )

    # 1. Configure IPv4 interfaces, sysctl icmp_ratelimit=0 for accurate MTR hop replies, and routing
    ip_plan = {
        "Prometheus-TSDB": [
            "ip addr flush dev eth0; ip addr add 10.174.10.10/24 dev eth0; ip link set eth0 up",
            "ip route replace default via 10.174.10.1",
            "mkdir -p /etc/prometheus /var/lib/prometheus",
        ],
        "MTR-Exporter-Probe": [
            "ip addr flush dev eth0; ip addr add 10.174.11.10/24 dev eth0; ip link set eth0 up",
            "ip route replace default via 10.174.11.1",
        ],
        "R1-Edge-FRR": [
            "ip addr flush dev eth0; ip addr add 10.174.10.1/24 dev eth0; ip link set eth0 up",
            "ip addr flush dev eth1; ip addr add 10.174.11.1/24 dev eth1; ip link set eth1 up",
            "ip addr flush dev eth2; ip addr add 10.174.12.1/30 dev eth2; ip link set eth2 up",
            "ip addr flush dev eth3; ip addr add 10.174.13.1/30 dev eth3; ip link set eth3 up",
            "tc qdisc del dev eth2 root 2>/dev/null || true",
            "sysctl -w net.ipv4.ip_forward=1 net.ipv4.icmp_ratelimit=0 >/dev/null",
        ],
        "R2-Primary-FRR": [
            "ip addr flush dev eth0; ip addr add 10.174.12.2/30 dev eth0; ip link set eth0 up",
            "ip addr flush dev eth1; ip addr add 10.174.24.1/30 dev eth1; ip link set eth1 up",
            "tc qdisc del dev eth0 root 2>/dev/null || true",
            "sysctl -w net.ipv4.ip_forward=1 net.ipv4.icmp_ratelimit=0 >/dev/null",
        ],
        "R3-Backup-FRR": [
            "ip addr flush dev eth0; ip addr add 10.174.13.2/30 dev eth0; ip link set eth0 up",
            "ip addr flush dev eth1; ip addr add 10.174.34.1/30 dev eth1; ip link set eth1 up",
            "sysctl -w net.ipv4.ip_forward=1 net.ipv4.icmp_ratelimit=0 >/dev/null",
        ],
        "App-Target-FRR": [
            "ip addr flush dev eth0; ip addr add 10.174.24.2/30 dev eth0; ip link set eth0 up",
            "ip addr flush dev eth1; ip addr add 10.174.34.2/30 dev eth1; ip link set eth1 up",
            "ip addr replace 10.174.50.10/32 dev lo",
            "sysctl -w net.ipv4.ip_forward=1 net.ipv4.icmp_ratelimit=0 >/dev/null",
        ],
    }
    for name, cmds in ip_plan.items():
        dexec(nodes[name], " && ".join(cmds))
    print("1. Configured IPv4 addressing and disabled ICMP rate limiting across all 6 nodes.")

    # 2. Ensure FRR bgpd is running and apply 4-AS Dual-Path eBGP configs
    for rname, cfile in [
        ("R1-Edge-FRR", "r1-edge-bgp.conf"),
        ("R2-Primary-FRR", "r2-primary-bgp.conf"),
        ("R3-Backup-FRR", "r3-backup-bgp.conf"),
        ("App-Target-FRR", "app-target-bgp.conf"),
    ]:
        cid = nodes[rname]
        dexec(cid, "pidof bgpd >/dev/null 2>&1 || /usr/lib/frr/bgpd -d -A 127.0.0.1")
        time.sleep(0.3)
        apply_frr_bgp(cid, CONFIGS_DIR / cfile)
    print("2. Applied 4-AS Dual-Path FRR eBGP configs (LP 200 Primary vs LP 100 Backup).")

    # 3. Deploy Alpine mtr 0.95 + mgumz/mtr-exporter v0.7.0 onto MTR-Exporter-Probe
    for f in alpine_mtr.iterdir():
        dst = f"/usr/sbin/{f.name}" if f.name.startswith("mtr") else f"/usr/lib/{f.name}"
        dcp(f, nodes["MTR-Exporter-Probe"], dst)
    dexec(
        nodes["MTR-Exporter-Probe"],
        "chmod +x /usr/sbin/mtr /usr/sbin/mtr-packet && "
        "ln -sf /usr/lib/libncursesw.so.6.3 /usr/lib/libncursesw.so.6 && "
        "ln -sf /usr/lib/libjansson.so.4.14.0 /usr/lib/libjansson.so.4",
    )
    dcp(mtr_exp_bin, nodes["MTR-Exporter-Probe"], "/usr/local/bin/mtr-exporter")
    dexec(nodes["MTR-Exporter-Probe"], "chmod +x /usr/local/bin/mtr-exporter")

    # 4. Deploy Prometheus v3.17.0 onto Prometheus-TSDB
    if subprocess.run(["docker", "exec", nodes["Prometheus-TSDB"], "test", "-x", "/usr/local/bin/prometheus"], capture_output=True).returncode != 0:
        dcp(prom_bin, nodes["Prometheus-TSDB"], "/usr/local/bin/prometheus")
        dexec(nodes["Prometheus-TSDB"], "chmod +x /usr/local/bin/prometheus")
    dcp(CONFIGS_DIR / "prometheus.yml", nodes["Prometheus-TSDB"], "/etc/prometheus/prometheus.yml")
    print("3. Deployed mtr 0.95, mtr-exporter v0.7.0, and Prometheus v3.17.0.")

    # 5. Restart mtr-exporter and Prometheus cleanly
    dexec(nodes["MTR-Exporter-Probe"], "killall -9 mtr-exporter mtr mtr-packet 2>/dev/null || true", check=False)
    dexec(nodes["Prometheus-TSDB"], "killall -9 prometheus 2>/dev/null || true", check=False)
    time.sleep(0.5)
    dexec(nodes["Prometheus-TSDB"], "rm -rf /var/lib/prometheus/*")

    dexec(
        nodes["MTR-Exporter-Probe"],
        "nohup /usr/local/bin/mtr-exporter -bind 0.0.0.0:8080 -mtr /usr/sbin/mtr "
        "-schedule '@every 3s' -- -n -c 3 -i 0.2 -G 1 10.174.50.10 >/var/log/mtr-exporter.log 2>&1 &",
    )
    dexec(
        nodes["Prometheus-TSDB"],
        "nohup /usr/local/bin/prometheus --config.file=/etc/prometheus/prometheus.yml "
        "--storage.tsdb.path=/var/lib/prometheus --web.listen-address=0.0.0.0:9090 >/var/log/prometheus.log 2>&1 &",
    )

    wait_port(nodes["MTR-Exporter-Probe"], "127.0.0.1", 8080)
    wait_port(nodes["Prometheus-TSDB"], "127.0.0.1", 9090)
    print("4. Verified mtr-exporter (:8080) and Prometheus TSDB (:9090) are listening.")


if __name__ == "__main__":
    main()
