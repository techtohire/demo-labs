#!/usr/bin/env python3
"""scripts/setup_lab.py — Provisions DNSCrypt-Proxy v2.1.22, local TLS DoH server, sdns:// stamp, and air-gap teardown."""
import base64
import hashlib
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-dnscrypt-proxy-doh-gateway-cloaking-blocklist")
DEMO_DIR = Path(__file__).resolve().parent.parent
DNSCRYPT_URL = "https://github.com/DNSCrypt/dnscrypt-proxy/releases/download/2.1.22/dnscrypt-proxy-linux_x86_64-2.1.22.tar.gz"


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
    chk = subprocess.run(["docker", "exec", cid, "sh", "-lc", sentinel], capture_output=True)
    if chk.returncode == 0:
        return
    dexec(cid, f"ip route del default 2>/dev/null || true; ip link set {oob_iface} up && udhcpc -i {oob_iface} -n -q -t 10 >/dev/null 2>&1 || true")
    dexec(cid, "echo 'nameserver 1.1.1.1' > /etc/resolv.conf")
    dexec(cid, f"apk add --no-cache {pkgs} >/dev/null")


def main():
    projs = [p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise RuntimeError(f"Project {PROJECT_NAME} not found. Run scripts/build_gns3_lab.py first.")
    pid = projs[0]["project_id"]
    api("POST", f"/v2/projects/{pid}/open")
    api("POST", f"/v2/projects/{pid}/nodes/start")
    time.sleep(3)

    nodes = {n["name"]: n for n in api("GET", f"/v2/projects/{pid}/nodes")}
    cids = {k: nodes[k]["properties"]["container_id"] for k in ("Corp-Client", "Edge-FRR-FW", "DMZ-DNSCrypt-Proxy", "Upstream-DoH-DNS")}
    print("[setup] Nodes started:", {k: v[:12] for k, v in cids.items()})

    # 1. Install packages & DNSCrypt-Proxy v2.1.22 via temporary OOB NAT
    provision_pkgs(cids["Edge-FRR-FW"], "eth3", "command -v tcpdump", "tcpdump")
    provision_pkgs(cids["Corp-Client"], "eth1", "command -v dig && command -v curl", "bind-tools curl")
    provision_pkgs(cids["Upstream-DoH-DNS"], "eth1", "command -v openssl", "openssl")
    provision_pkgs(cids["DMZ-DNSCrypt-Proxy"], "eth1", "test -x /usr/local/bin/dnscrypt-proxy", "curl tar")

    chk_dc = subprocess.run(["docker", "exec", cids["DMZ-DNSCrypt-Proxy"], "sh", "-lc", "test -x /usr/local/bin/dnscrypt-proxy"], capture_output=True)
    if chk_dc.returncode != 0:
        dexec(cids["DMZ-DNSCrypt-Proxy"], "ip route del default 2>/dev/null || true; ip link set eth1 up && udhcpc -i eth1 -n -q -t 10 >/dev/null 2>&1 || true")
        dexec(cids["DMZ-DNSCrypt-Proxy"], "echo 'nameserver 1.1.1.1' > /etc/resolv.conf")
        dexec(
            cids["DMZ-DNSCrypt-Proxy"],
            f"curl -fsSL '{DNSCRYPT_URL}' | tar -xz -C /tmp && mv /tmp/linux-x86_64/dnscrypt-proxy /usr/local/bin/dnscrypt-proxy && chmod +x /usr/local/bin/dnscrypt-proxy",
        )
    print("[setup] DNSCrypt-Proxy v2.1.22, dig, openssl, and tcpdump provisioned cleanly.")

    # 2. Tear down OOB interfaces for strict air-gap
    dexec(cids["Edge-FRR-FW"], "ip link set eth3 down; ip addr flush dev eth3")
    dexec(cids["Corp-Client"], "ip link set eth1 down; ip addr flush dev eth1")
    dexec(cids["DMZ-DNSCrypt-Proxy"], "ip link set eth1 down; ip addr flush dev eth1")
    dexec(cids["Upstream-DoH-DNS"], "ip link set eth1 down; ip addr flush dev eth1")

    # 3. Configure routed lab IPs & default gateways
    dexec(
        cids["Edge-FRR-FW"],
        "ip addr flush dev eth0; ip addr flush dev eth1; ip addr flush dev eth2; "
        "ip addr add 10.66.10.1/24 dev eth0 && ip link set eth0 up && "
        "ip addr add 172.16.66.1/24 dev eth1 && ip link set eth1 up && "
        "ip addr add 10.66.30.1/24 dev eth2 && ip link set eth2 up",
    )
    dexec(
        cids["Corp-Client"],
        "ip addr flush dev eth0; ip addr add 10.66.10.10/24 dev eth0 && ip link set eth0 up && "
        "ip route replace default via 10.66.10.1",
    )
    dexec(
        cids["DMZ-DNSCrypt-Proxy"],
        "ip addr flush dev eth0; ip addr add 172.16.66.10/24 dev eth0 && ip link set eth0 up && "
        "ip route replace default via 172.16.66.1",
    )
    dexec(
        cids["Upstream-DoH-DNS"],
        "ip addr flush dev eth0; ip addr add 10.66.30.10/24 dev eth0 && ip link set eth0 up && "
        "ip route replace default via 10.66.30.1",
    )

    # 4. Deploy Edge-FRR-FW zero-bypass firewall policy
    dcp(DEMO_DIR / "configs" / "edge-firewall.sh", cids["Edge-FRR-FW"], "/etc/edge-firewall.sh")
    dexec(cids["Edge-FRR-FW"], "chmod +x /etc/edge-firewall.sh && /etc/edge-firewall.sh")

    # 5. Generate TLS cert for Upstream-DoH-DNS (doh.corp.lab / 10.66.30.10) & boot RFC 8484 DoH server on :443
    dexec(
        cids["Upstream-DoH-DNS"],
        "mkdir -p /etc/doh && openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:prime256v1 -nodes "
        "-keyout /etc/doh/doh.key -out /etc/doh/doh.crt -days 30 -subj '/CN=doh.corp.lab' "
        "-addext 'subjectAltName=DNS:doh.corp.lab,IP:10.66.30.10' >/dev/null 2>&1 && "
        "openssl asn1parse -in /etc/doh/doh.crt -strparse 4 -out /etc/doh/tbs.der -noout",
    )
    crt_pem = dexec(cids["Upstream-DoH-DNS"], "cat /etc/doh/doh.crt")
    tbs_b64 = dexec(cids["Upstream-DoH-DNS"], "base64 -w0 /etc/doh/tbs.der")
    h_tbs = hashlib.sha256(base64.b64decode(tbs_b64)).digest()

    # Build RFC-compliant DNS Stamp (sdns://) pinning 10.66.30.10 + TBS hash + doh.corp.lab + /dns-query
    buf = bytearray([0x02]) + (0).to_bytes(8, "little")
    for b in (b"10.66.30.10", h_tbs, b"doh.corp.lab", b"/dns-query"):
        buf.append(len(b))
        buf.extend(b)
    stamp = "sdns://" + base64.urlsafe_b64encode(bytes(buf)).decode().rstrip("=")

    dcp(DEMO_DIR / "configs" / "doh_upstream.py", cids["Upstream-DoH-DNS"], "/etc/doh/doh_upstream.py")
    dexec(cids["Upstream-DoH-DNS"], "killall python3 2>/dev/null || true")
    dexec(cids["Upstream-DoH-DNS"], "nohup python3 /etc/doh/doh_upstream.py >/var/log/doh.log 2>&1 </dev/null &")
    time.sleep(1)

    # 6. Deploy DNSCrypt-Proxy v2.1.22 config, cloaking rules, blocklist & CA trust anchor on DMZ-DNSCrypt-Proxy
    dexec(cids["DMZ-DNSCrypt-Proxy"], "mkdir -p /etc/dnscrypt-proxy /var/log/dnscrypt-proxy && rm -f /var/log/dnscrypt-proxy/*.log")
    dexec(cids["DMZ-DNSCrypt-Proxy"], f"cat <<'EOF' > /etc/dnscrypt-proxy/doh-ca.crt\n{crt_pem}\nEOF")
    dcp(DEMO_DIR / "configs" / "cloaking-rules.txt", cids["DMZ-DNSCrypt-Proxy"], "/etc/dnscrypt-proxy/cloaking-rules.txt")
    dcp(DEMO_DIR / "configs" / "blocked-names.txt", cids["DMZ-DNSCrypt-Proxy"], "/etc/dnscrypt-proxy/blocked-names.txt")

    toml_cfg = f"""# DNSCrypt-Proxy v2.1.22 Encrypted DoH Gateway, Cloaking & Blocklist Config (Demo #65)
listen_addresses = ['172.16.66.10:53']
server_names = ['lab-doh-upstream']
ipv4_servers = false
ipv6_servers = false
dnscrypt_servers = false
doh_servers = true
require_dnssec = false
require_nolog = false
require_nofilter = false
ignore_system_dns = true
netprobe_timeout = 0
cache = false
cloaking_rules = '/etc/dnscrypt-proxy/cloaking-rules.txt'

[blocked_names]
  blocked_names_file = '/etc/dnscrypt-proxy/blocked-names.txt'
  log_file = '/var/log/dnscrypt-proxy/blocked.log'

[query_log]
  file = '/var/log/dnscrypt-proxy/query.log'

[static.'lab-doh-upstream']
  stamp = '{stamp}'
"""
    (DEMO_DIR / "configs" / "dnscrypt-proxy.toml").write_text(toml_cfg)
    dcp(DEMO_DIR / "configs" / "dnscrypt-proxy.toml", cids["DMZ-DNSCrypt-Proxy"], "/etc/dnscrypt-proxy/dnscrypt-proxy.toml")

    dexec(cids["DMZ-DNSCrypt-Proxy"], "killall dnscrypt-proxy 2>/dev/null || true")
    dexec(
        cids["DMZ-DNSCrypt-Proxy"],
        "nohup env SSL_CERT_FILE=/etc/dnscrypt-proxy/doh-ca.crt /usr/local/bin/dnscrypt-proxy "
        "-config /etc/dnscrypt-proxy/dnscrypt-proxy.toml >/var/log/dnscrypt-proxy/daemon.log 2>&1 </dev/null &",
    )
    time.sleep(2.5)

    ver = dexec(cids["DMZ-DNSCrypt-Proxy"], "/usr/local/bin/dnscrypt-proxy -version")
    print(f"[setup] DNSCrypt-Proxy v{ver} + TLS DoH Upstream (:443) live & air-gapped!")


if __name__ == "__main__":
    main()
