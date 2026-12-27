#!/usr/bin/env python3
"""Provision live GNS3 nodes with VictoriaMetrics v1.159.0, vmalert, firewall policy, and telemetry services."""
import json
import os
import pathlib
import subprocess
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-victoriametrics-secops-metricsql-alerting"
VM_VERSION = os.environ.get("VM_VERSION", "v1.159.0")
BASE_DIR = pathlib.Path(__file__).resolve().parent.parent
CFG_DIR = BASE_DIR / "configs"


def api(path):
    with urllib.request.urlopen(f"{GNS3_SERVER}/v2{path}", timeout=20) as resp:
        return json.loads(resp.read().decode())


def get_containers():
    projs = [p for p in api("/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise RuntimeError(f"Project {PROJECT_NAME} not found; run scripts/build_gns3_lab.py first.")
    pid = projs[0]["project_id"]
    nodes = api(f"/projects/{pid}/nodes")
    return pid, {n["name"]: n["properties"]["container_id"] for n in nodes if n["node_type"] == "docker"}


def dexec(cid, cmd, check=True):
    res = subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)
    if check and res.returncode != 0:
        raise RuntimeError(f"Command failed on {cid[:12]}:\nCMD: {cmd}\nOUT: {res.stdout}\nERR: {res.stderr}")
    return res.stdout.strip()


def dcp(local_path, cid, remote_path):
    subprocess.run(["docker", "cp", str(local_path), f"{cid}:{remote_path}"], check=True)


def dstart(cid, cmd):
    subprocess.run(["docker", "exec", "-d", cid, "sh", "-c", cmd], check=True)


def main():
    pid, cids = get_containers()
    print(f"Found project {pid} containers: {list(cids.keys())}")

    # 1. Configure L3 addressing & routing across all 4 nodes
    dexec(
        cids["WAN-Attacker"],
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.240.10.10/24 dev eth0; "
        "ip route replace default via 10.240.10.1",
    )
    dexec(
        cids["Edge-FRR"],
        "sysctl -w net.ipv4.ip_forward=1 >/dev/null; "
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.240.10.1/24 dev eth0; "
        "ip addr flush dev eth1; ip link set eth1 up; ip addr add 172.16.240.1/24 dev eth1; "
        "ip addr flush dev eth2; ip link set eth2 up; ip addr add 10.240.30.1/24 dev eth2",
    )
    dexec(
        cids["DMZ-Web-App"],
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 172.16.240.10/24 dev eth0; "
        "ip route replace default via 172.16.240.1",
    )
    dexec(
        cids["SecOps-VictoriaMetrics"],
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.240.30.10/24 dev eth0; "
        "ip link set eth1 up; udhcpc -i eth1 -n -q >/dev/null 2>&1 || true; "
        "ip route replace 10.240.10.0/24 via 10.240.30.1; "
        "ip route replace 172.16.240.0/24 via 10.240.30.1",
    )
    print("[1/5] Configured L3 addressing across WAN (10.240.10.0/24), DMZ (172.16.240.0/24), SecOps (10.240.30.0/24)")

    # 2. Download VictoriaMetrics + vmutils binaries on SecOps-VictoriaMetrics (via OOB-NAT)
    vm_cid = cids["SecOps-VictoriaMetrics"]
    has_vm = dexec(vm_cid, "test -x /usr/local/bin/victoria-metrics-prod && test -x /usr/local/bin/vmalert-prod && echo yes || echo no")
    if has_vm != "yes":
        print(f"[2/5] Installing curl & downloading VictoriaMetrics {VM_VERSION} + vmutils {VM_VERSION} via OOB-NAT...")
        dexec(
            vm_cid,
            f"apk add --no-cache curl ca-certificates >/dev/null && "
            f"mkdir -p /etc/vm /var/lib/victoriametrics && "
            f"curl -fsSL https://github.com/VictoriaMetrics/VictoriaMetrics/releases/download/{VM_VERSION}/victoria-metrics-linux-amd64-{VM_VERSION}.tar.gz | tar -xz -C /usr/local/bin && "
            f"curl -fsSL https://github.com/VictoriaMetrics/VictoriaMetrics/releases/download/{VM_VERSION}/vmutils-linux-amd64-{VM_VERSION}.tar.gz | tar -xz -C /usr/local/bin vmalert-prod && "
            f"chmod +x /usr/local/bin/victoria-metrics-prod /usr/local/bin/vmalert-prod",
        )
    else:
        dexec(vm_cid, "mkdir -p /etc/vm /var/lib/victoriametrics")
    print("[2/5] VictoriaMetrics binaries ready:", dexec(vm_cid, "/usr/local/bin/victoria-metrics-prod -version"))

    # Bring down temporary OOB-NAT link so verification runs 100% air-gapped!
    dexec(vm_cid, "ip link set eth1 down; ip route replace default via 10.240.30.1")

    # 3. Deploy Edge-FRR firewall flood guard + telemetry exporter
    edge_cid = cids["Edge-FRR"]
    dcp(CFG_DIR / "edge-frr-firewall.sh", edge_cid, "/usr/local/bin/edge-frr-firewall.sh")
    dcp(CFG_DIR / "edge_exporter.py", edge_cid, "/usr/local/bin/edge_exporter.py")
    dexec(edge_cid, "chmod +x /usr/local/bin/edge-frr-firewall.sh && /usr/local/bin/edge-frr-firewall.sh && (killall python3 2>/dev/null || true)")
    dstart(edge_cid, "python3 /usr/local/bin/edge_exporter.py >/tmp/edge_exporter.log 2>&1")
    print("[3/5] Edge-FRR iptables-nft flood-guard + :9100 exporter running")

    # 4. Deploy DMZ-Web-App on :8080
    dmz_cid = cids["DMZ-Web-App"]
    dcp(CFG_DIR / "dmz_web_app.py", dmz_cid, "/usr/local/bin/dmz_web_app.py")
    dexec(dmz_cid, "killall python3 2>/dev/null || true")
    dstart(dmz_cid, "python3 /usr/local/bin/dmz_web_app.py >/tmp/dmz_web_app.log 2>&1")
    print("[4/5] DMZ-Web-App running on 172.16.240.10:8080")

    # 5. Deploy configs + start VictoriaMetrics (:8428), Webhook Receiver (:9093), and vmalert (:8880)
    dcp(CFG_DIR / "scrape.yml", vm_cid, "/etc/vm/scrape.yml")
    dcp(CFG_DIR / "secops-alerts.yml", vm_cid, "/etc/vm/secops-alerts.yml")
    dcp(CFG_DIR / "alert_webhook.py", vm_cid, "/usr/local/bin/alert_webhook.py")
    dexec(
        vm_cid,
        "(killall victoria-metrics-prod vmalert-prod python3 2>/dev/null || true); "
        "rm -rf /var/lib/victoriametrics/* /tmp/vmalert-webhook-alerts.json",
    )
    dstart(vm_cid, "python3 /usr/local/bin/alert_webhook.py >/tmp/alert_webhook.log 2>&1")
    dstart(
        vm_cid,
        "/usr/local/bin/victoria-metrics-prod "
        "-storageDataPath=/var/lib/victoriametrics "
        "-httpListenAddr=:8428 "
        "-promscrape.config=/etc/vm/scrape.yml "
        "-retentionPeriod=7d "
        "-search.latencyOffset=1s "
        ">/tmp/victoriametrics.log 2>&1",
    )
    time.sleep(2)
    dstart(
        vm_cid,
        "/usr/local/bin/vmalert-prod "
        "-rule=/etc/vm/secops-alerts.yml "
        "-datasource.url=http://127.0.0.1:8428 "
        "-remoteWrite.url=http://127.0.0.1:8428 "
        "-remoteRead.url=http://127.0.0.1:8428 "
        "-notifier.url=http://127.0.0.1:9093 "
        "-evaluationInterval=2s "
        "-httpListenAddr=:8880 "
        ">/tmp/vmalert.log 2>&1",
    )
    time.sleep(3)
    print("[5/5] VictoriaMetrics (:8428), vmalert (:8880), and Webhook (:9093) started on SecOps-VictoriaMetrics!")


if __name__ == "__main__":
    main()
