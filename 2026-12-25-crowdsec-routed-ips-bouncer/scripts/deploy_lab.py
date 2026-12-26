#!/usr/bin/env python3
"""
Deploys and configures all nodes in the CrowdSec Routed IPS & Automated nftables Bouncer GNS3 lab:
- Attacker-Host (198.51.100.10/24) & Legit-Client (198.51.100.20/24)
- Edge-IOSv (Cisco IOSv 15.9.3-M12 QEMU — OSPF Area 0 WAN Edge)
- CrowdSec-GW (FRR OSPF + Nginx Reverse Proxy + CrowdSec v1.8.3 + nftables Firewall Bouncer v0.0.38)
- DMZ-WebApp (172.16.80.10:8080 protected backend microservice)

Usage:
  GNS3_SERVER=http://127.0.0.1:3080 python3 scripts/deploy_lab.py
"""
import json
import os
import socket
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-crowdsec-routed-ips-bouncer")
ROOT = Path(__file__).resolve().parent.parent
CONFIGS = ROOT / "configs"


def api(method: str, path: str, data=None):
    url = f"{GNS3_SERVER}/v2{path}"
    body = json.dumps(data).encode() if data is not None else None
    headers = {"Content-Type": "application/json"} if body else {}
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read().decode()
        return json.loads(raw) if raw else {}


def get_project_nodes():
    projs = api("GET", "/projects")
    pid = next(p["project_id"] for p in projs if p["name"] == PROJECT_NAME)
    nodes = api("GET", f"/projects/{pid}/nodes")
    return pid, {n["name"]: n for n in nodes}


def dexec(node, cmd: str, check: bool = True, input_bytes: bytes = None):
    cid = node["properties"]["container_id"]
    p = subprocess.run(
        ["docker", "exec", "-i", cid, "sh", "-c", cmd],
        input=input_bytes,
        capture_output=True,
    )
    if check and p.returncode != 0:
        raise RuntimeError(
            f"[{node['name']}] cmd failed ({p.returncode}): {cmd}\n"
            f"STDOUT: {p.stdout.decode(errors='ignore')}\n"
            f"STDERR: {p.stderr.decode(errors='ignore')}"
        )
    return p.stdout.decode(errors="ignore")


def configure_iosv_console(port: int, cfg_text: str):
    """Configures Cisco IOSv over GNS3 telnet console cleanly."""
    print(f"[IOSv] Connecting to Edge-IOSv telnet console on 127.0.0.1:{port} ...")
    s = socket.create_connection(("127.0.0.1", port), timeout=10)
    s.settimeout(2.0)

    def read_all(wait=1.0):
        time.sleep(wait)
        buf = b""
        while True:
            try:
                chunk = s.recv(4096)
                if not chunk:
                    break
                buf += chunk
            except socket.timeout:
                break
        return buf.decode(errors="ignore")

    def send(line: str, wait: float = 0.6):
        s.sendall((line + "\r\n").encode())
        return read_all(wait)

    # Wait until IOSv finishes booting (up to 150s)
    ready = False
    deadline = time.time() + 150
    while time.time() < deadline:
        s.sendall(b"\r\n")
        out = read_all(2.0)
        if "Would you like to enter the initial configuration dialog?" in out:
            print("[IOSv] Dismissing initial configuration dialog ...")
            send("no", 4.0)
            send("", 3.0)
        elif "Press RETURN to get started" in out:
            send("", 2.0)
        elif "Router>" in out or "Router#" in out or "Edge-IOSv>" in out or "Edge-IOSv#" in out:
            ready = True
            break
    if not ready:
        s.close()
        raise RuntimeError("Timed out waiting for Edge-IOSv console prompt")

    print("[IOSv] Console ready! Pushing OSPF Area 0 edge configuration ...")
    send("enable", 0.8)
    send("terminal length 0", 0.5)
    send("configure terminal", 0.6)
    for raw_line in cfg_text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("!"):
            continue
        send(line, 0.35)
    send("end", 0.8)
    send("write memory", 2.5)
    out = send("show ip interface brief", 1.0)
    print(out.strip())
    s.close()


def main():
    pid, nodes = get_project_nodes()
    print(f"[INFO] Deploying lab on project {PROJECT_NAME} ({pid})")

    # 1. Configure Attacker-Host, Legit-Client, and DMZ-WebApp
    print("[1/5] Configuring Attacker-Host, Legit-Client & DMZ-WebApp ...")
    dexec(nodes["Attacker-Host"], """
        ip addr flush dev eth0 || true
        ip link set eth0 up
        ip addr add 198.51.100.10/24 dev eth0
        ip route replace default via 198.51.100.1
    """)
    dexec(nodes["Legit-Client"], """
        ip addr flush dev eth0 || true
        ip link set eth0 up
        ip addr add 198.51.100.20/24 dev eth0
        ip route replace default via 198.51.100.1
    """)
    dexec(nodes["DMZ-WebApp"], "cat > /opt/dmz_webapp.py", input_bytes=(CONFIGS / "dmz_webapp.py").read_bytes())
    dexec(nodes["DMZ-WebApp"], """
        ip addr flush dev eth0 || true
        ip link set eth0 up
        ip addr add 172.16.80.10/24 dev eth0
        ip route replace default via 172.16.80.1
        [ -f /run/dmz_webapp.pid ] && kill $(cat /run/dmz_webapp.pid) 2>/dev/null || true
        nohup python3 /opt/dmz_webapp.py >/var/log/dmz_webapp.log 2>&1 &
        echo $! > /run/dmz_webapp.pid
    """)

    # 2. Bootstrap CrowdSec-GW packages, CrowdSec v1.8.3, Hub collections & nftables Bouncer v0.0.38
    gw = nodes["CrowdSec-GW"]
    print("[2/5] Installing Nginx, nftables, CrowdSec v1.8.3 & nftables Bouncer on CrowdSec-GW ...")
    dexec(gw, """
        set -e
        ip link set eth2 up
        udhcpc -i eth2 -n -q -t 8 || true
        apk add --no-cache nginx nftables curl ca-certificates tcpdump python3 tar xz
        mkdir -p /run/nginx /var/log/nginx /etc/crowdsec /etc/crowdsec/hub /etc/crowdsec/notifications /usr/local/lib/crowdsec/plugins /var/lib/crowdsec/data /etc/crowdsec/bouncers /tmp/cs-install
        if [ ! -x /usr/local/bin/crowdsec ]; then
            cd /tmp/cs-install
            curl -fsSL -o cs.tgz https://github.com/crowdsecurity/crowdsec/releases/download/v1.8.3/crowdsec-release.tgz
            tar -xzf cs.tgz
            CSDIR=$(ls -d crowdsec-v*)
            install -m 755 "$CSDIR/cmd/crowdsec/crowdsec" /usr/local/bin/crowdsec
            install -m 755 "$CSDIR/cmd/crowdsec-cli/cscli" /usr/local/bin/cscli
            cp -r "$CSDIR/config/"* /etc/crowdsec/
            rm -rf /tmp/cs-install/*
        fi
        if [ ! -x /usr/local/bin/crowdsec-firewall-bouncer ]; then
            cd /tmp/cs-install
            curl -fsSL -o bouncer.tgz https://github.com/crowdsecurity/cs-firewall-bouncer/releases/download/v0.0.38/crowdsec-firewall-bouncer-linux-amd64.tgz
            tar -xzf bouncer.tgz
            BDIR=$(ls -d crowdsec-firewall-bouncer-*)
            install -m 755 "$BDIR/crowdsec-firewall-bouncer" /usr/local/bin/crowdsec-firewall-bouncer
            rm -rf /tmp/cs-install/*
        fi
    """)

    # Write Nginx & CrowdSec acquisition configs + FRR OSPF config
    dexec(gw, "cat > /etc/nginx/nginx.conf", input_bytes=(CONFIGS / "nginx-dmz-proxy.conf").read_bytes())
    dexec(gw, "cat > /etc/crowdsec/acquis.yaml", input_bytes=(CONFIGS / "acquis.yaml").read_bytes())
    dexec(gw, "cat > /etc/frr/frr.conf", input_bytes=(CONFIGS / "CrowdSec-GW-frr.conf").read_bytes())
    dexec(gw, """
        set -e
        sed -i 's/^ospfd=no/ospfd=yes/' /etc/frr/daemons
        touch /var/log/nginx/access.log /var/log/nginx/error.log
        # Configure local CrowdSec config.yaml cleanly (disable online CAPI enrollment for isolated lab)
        cat > /etc/crowdsec/config.yaml <<'EOF'
common:
  daemonize: false
  log_media: file
  log_level: info
  log_dir: /var/log/
  working_dir: .
config_paths:
  config_dir: /etc/crowdsec/
  data_dir: /var/lib/crowdsec/data/
  simulation_path: /etc/crowdsec/simulation.yaml
  hub_dir: /etc/crowdsec/hub/
  index_path: /etc/crowdsec/hub/.index.json
  notification_dir: /etc/crowdsec/notifications/
  plugin_dir: /usr/local/lib/crowdsec/plugins/
crowdsec_service:
  acquisition_path: /etc/crowdsec/acquis.yaml
  parser_routines: 1
cscli:
  output: human
  hub_branch: master
db_config:
  log_level: info
  type: sqlite
  db_path: /var/lib/crowdsec/data/crowdsec.db
  flush:
    max_items: 5000
    max_age: 7d
api:
  client:
    insecure_skip_verify: false
    credentials_path: /etc/crowdsec/local_api_credentials.yaml
  server:
    log_level: info
    listen_uri: 127.0.0.1:8080
    profiles_path: /etc/crowdsec/profiles.yaml
    trusted_ips:
      - 127.0.0.1
      - ::1
prometheus:
  enabled: true
  level: full
  listen_addr: 127.0.0.1
  listen_port: 6060
EOF
        # Initialize machine credentials, update Hub index & install official nginx + http-cve collections
        cscli machines delete localhost --force >/dev/null 2>&1 || true
        cscli machines add localhost --auto --force
        cscli hub update
        cscli collections install crowdsecurity/linux crowdsecurity/nginx crowdsecurity/base-http-scenarios --force
        # Register nftables firewall bouncer and capture API key
        cscli bouncers delete nftables-gw-bouncer >/dev/null 2>&1 || true
        BKEY=$(cscli bouncers add nftables-gw-bouncer -o raw)
        cat > /etc/crowdsec/bouncers/crowdsec-firewall-bouncer.yaml <<EOF
mode: nftables
update_frequency: 2s
log_mode: file
log_dir: /var/log/
log_level: info
log_compression: true
log_max_size: 20
log_max_backups: 2
log_max_age: 7
api_url: http://127.0.0.1:8080/
api_key: ${BKEY}
insecure_skip_verify: false
disable_ipv6: true
deny_action: DROP
deny_log: true
deny_log_prefix: "crowdsec: "
blacklists_ipv4: crowdsec-blacklists
nftables:
  ipv4:
    enabled: true
    set-only: false
    table: crowdsec
    chain: crowdsec-chain
    priority: -10
  ipv6:
    enabled: false
nftables_hooks:
  - input
  - forward
EOF
    """)
    print("  [OK] CrowdSec v1.8.3, Hub nginx/http collections & nftables bouncer configured!")

    # 3. Restart CrowdSec-GW cleanly via GNS3 API so FRR reloads ospfd + frr.conf cleanly (never frrinit.sh restart!)
    print("[3/5] Restarting CrowdSec-GW via GNS3 API so FRR OSPF loads cleanly ...")
    api("POST", f"/projects/{pid}/nodes/{gw['node_id']}/stop", {})
    time.sleep(2)
    api("POST", f"/projects/{pid}/nodes/{gw['node_id']}/start", {})
    time.sleep(4)
    _, nodes = get_project_nodes()
    gw = nodes["CrowdSec-GW"]

    # Bring down OOB eth2 so lab routing is 100% clean OSPF, then start Nginx, CrowdSec & nftables Bouncer
    dexec(gw, """
        set -e
        ip link set eth2 down || true
        sysctl -w net.ipv4.ip_forward=1 >/dev/null
        mkdir -p /run/nginx /var/log/nginx
        touch /var/log/nginx/access.log /var/log/nginx/error.log
        killall nginx 2>/dev/null || true
        killall crowdsec-firewall-bouncer 2>/dev/null || true
        killall crowdsec 2>/dev/null || true
        sleep 1
        nginx
        nohup crowdsec -c /etc/crowdsec/config.yaml >/var/log/crowdsec-stdout.log 2>&1 &
        sleep 4
        nohup crowdsec-firewall-bouncer -c /etc/crowdsec/bouncers/crowdsec-firewall-bouncer.yaml >/var/log/bouncer-stdout.log 2>&1 &
        sleep 3
        cscli bouncers list
        nft list table ip crowdsec
    """)
    print("  [OK] Nginx, CrowdSec LAPI & nftables firewall bouncer are LIVE on CrowdSec-GW!")

    # 4. Configure Edge-IOSv (Cisco IOSv 15.9 QEMU) via telnet console
    print("[4/5] Configuring Edge-IOSv (Cisco IOSv 15.9.3-M12 QEMU) ...")
    configure_iosv_console(nodes["Edge-IOSv"]["console"], (CONFIGS / "Edge-IOSv.cfg").read_text())

    # 5. Wait for OSPF Area 0 FULL adjacency between Edge-IOSv (10.255.255.80) & CrowdSec-GW (10.255.255.81)
    print("[5/5] Waiting for OSPF Area 0 FULL adjacency between Edge-IOSv & CrowdSec-GW ...")
    for attempt in range(30):
        out = dexec(gw, "vtysh -c 'show ip ospf neighbor'", check=False)
        if "Full" in out and "10.255.255.80" in out:
            print("  [OK] OSPF Area 0 FULL!\n" + out.strip())
            break
        time.sleep(2)
    else:
        print("  [WARN] OSPF neighbor output:\n" + dexec(gw, "vtysh -c 'show ip ospf neighbor'", check=False))

    # Save a sanitized copy of crowdsec-firewall-bouncer.yaml (API key redacted!) into configs/
    bouncer_yaml = dexec(gw, "cat /etc/crowdsec/bouncers/crowdsec-firewall-bouncer.yaml")
    sanitized = "\n".join(
        "api_key: <GENERATED_BY_CSCLI_BOUNCERS_ADD>" if ln.startswith("api_key:") else ln
        for ln in bouncer_yaml.splitlines()
    ) + "\n"
    (CONFIGS / "crowdsec-firewall-bouncer.yaml").write_text(sanitized)
    print("[DONE] CrowdSec Routed IPS GNS3 Lab deployed cleanly!")


if __name__ == "__main__":
    main()
