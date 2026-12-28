#!/usr/bin/env python3
"""Provision GNS3 nodes with Smallstep step-ca v0.31.0, step CLI v0.31.1, ACME provisioner & mTLS service."""
import json
import os
import pathlib
import subprocess
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-smallstep-private-ca-acme-mtls"
CA_VERSION = os.environ.get("STEP_CA_VERSION", "0.31.0")
CLI_VERSION = os.environ.get("STEP_CLI_VERSION", "0.31.1")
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

    # 1. Configure 3-zone L3 addressing
    dexec(
        cids["Edge-FRR"],
        "sysctl -w net.ipv4.ip_forward=1 >/dev/null; "
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.29.10.1/24 dev eth0; "
        "ip addr flush dev eth1; ip link set eth1 up; ip addr add 172.16.29.1/24 dev eth1; "
        "ip addr flush dev eth2; ip link set eth2 up; ip addr add 10.29.30.1/24 dev eth2",
    )
    dexec(
        cids["DMZ-Service"],
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 172.16.29.10/24 dev eth0; "
        "ip route replace default via 172.16.29.1",
    )
    dexec(
        cids["Corp-Client"],
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.29.30.10/24 dev eth0; "
        "ip route replace default via 10.29.30.1",
    )
    dexec(
        cids["Internal-PKI-CA"],
        "ip addr flush dev eth0; ip link set eth0 up; ip addr add 10.29.10.10/24 dev eth0; "
        "ip link set eth1 up; udhcpc -i eth1 -n -q >/dev/null 2>&1 || true; "
        "ip route replace 172.16.29.0/24 via 10.29.10.1; "
        "ip route replace 10.29.30.0/24 via 10.29.10.1",
    )
    print("[1/5] Configured L3 addressing: PKI (10.29.10.0/24), DMZ (172.16.29.0/24), Client (10.29.30.0/24)")

    # 2. Download step-ca + step CLI on Internal-PKI-CA via OOB-NAT, then distribute step CLI to DMZ & Client
    ca_cid = cids["Internal-PKI-CA"]
    has_bins = dexec(ca_cid, "test -x /usr/local/bin/step-ca && test -x /usr/local/bin/step && echo yes || echo no")
    if has_bins != "yes":
        print(f"[2/5] Installing curl & downloading step-ca v{CA_VERSION} + step CLI v{CLI_VERSION} via OOB-NAT...")
        dexec(
            ca_cid,
            f"apk add --no-cache curl ca-certificates >/dev/null && "
            f"mkdir -p /tmp/sdl && "
            f"curl -fsSL https://github.com/smallstep/certificates/releases/download/v{CA_VERSION}/step-ca_linux_amd64.tar.gz | tar -xz -C /tmp/sdl && "
            f"find /tmp/sdl -name step-ca -type f -exec mv {{}} /usr/local/bin/step-ca \\; && "
            f"curl -fsSL https://github.com/smallstep/cli/releases/download/v{CLI_VERSION}/step_linux_{CLI_VERSION}_amd64.tar.gz | tar -xz -C /tmp/sdl && "
            f"find /tmp/sdl -name step -type f -exec mv {{}} /usr/local/bin/step \\; && "
            f"chmod +x /usr/local/bin/step-ca /usr/local/bin/step && rm -rf /tmp/sdl",
        )
    # Copy step CLI binary from Internal-PKI-CA to DMZ-Service & Corp-Client (zero internet needed on DMZ/Client!)
    subprocess.run(["docker", "cp", f"{ca_cid}:/usr/local/bin/step", "/tmp/step-cli-lab29"], check=True)
    for target_name in ("DMZ-Service", "Corp-Client"):
        dcp("/tmp/step-cli-lab29", cids[target_name], "/usr/local/bin/step")
        dexec(cids[target_name], "chmod +x /usr/local/bin/step")
    os.remove("/tmp/step-cli-lab29")
    print("[2/5] Binaries ready:", dexec(ca_cid, "/usr/local/bin/step-ca version | head -n 1"))

    # Disable temporary OOB-NAT immediately so PKI runs 100% air-gapped!
    dexec(ca_cid, "ip link set eth1 down; ip route replace default via 10.29.10.1")

    # 3. Initialize Private Root + Intermediate CA + ACME provisioner & start step-ca (:9000)
    dexec(
        ca_cid,
        "(killall step-ca 2>/dev/null || true); rm -rf /root/.step /tmp/step-ca.log /tmp/ca-pass.txt && "
        "printf 'LabPkiPass2026!' > /tmp/ca-pass.txt && "
        "/usr/local/bin/step ca init --deployment-type=standalone "
        "--name='Corp-Internal-PKI' --dns='10.29.10.10,pki.corp.example' "
        "--address='0.0.0.0:9000' --provisioner='netops-jwk' "
        "--password-file=/tmp/ca-pass.txt --provisioner-password-file=/tmp/ca-pass.txt --acme >/dev/null",
    )
    dstart(ca_cid, "/usr/local/bin/step-ca /root/.step/config/ca.json --password-file=/tmp/ca-pass.txt >/tmp/step-ca.log 2>&1")
    time.sleep(3)
    fp = dexec(ca_cid, "/usr/local/bin/step certificate fingerprint /root/.step/certs/root_ca.crt")
    dexec(ca_cid, f"echo '{fp}' > /tmp/root-fp.txt")
    print(f"[3/5] step-ca v{CA_VERSION} running on 10.29.10.10:9000 (Root FP: {fp[:16]}...)")

    # 4. Bootstrap DMZ-Service & enroll short-lived 24h TLS server certificate across Edge-FRR!
    dmz_cid = cids["DMZ-Service"]
    dcp(CFG_DIR / "mtls_server.py", dmz_cid, "/usr/local/bin/mtls_server.py")
    dexec(
        dmz_cid,
        f"rm -rf /root/.step /etc/dmz-tls && mkdir -p /etc/dmz-tls && "
        f"printf 'LabPkiPass2026!' > /tmp/prov-pass.txt && "
        f"/usr/local/bin/step ca bootstrap --ca-url https://10.29.10.10:9000 --fingerprint {fp} --force >/dev/null && "
        f"cp /root/.step/certs/root_ca.crt /etc/dmz-tls/root_ca.crt && "
        f"/usr/local/bin/step ca certificate '172.16.29.10' /etc/dmz-tls/server.crt /etc/dmz-tls/server.key "
        f"--san 172.16.29.10 --san dmz.corp.example --provisioner netops-jwk --provisioner-password-file /tmp/prov-pass.txt --not-after 24h --force >/dev/null && "
        f"(killall python3 2>/dev/null || true)",
    )
    dstart(dmz_cid, "python3 /usr/local/bin/mtls_server.py >/tmp/mtls_server.log 2>&1")
    print("[4/5] DMZ-Service enrolled 24h X.509 cert & started strict mTLS HTTPS server (:8443)")

    # 5. Bootstrap Corp-Client trust store + enroll valid client cert & rogue self-signed cert for tests
    cli_cid = cids["Corp-Client"]
    dexec(
        cli_cid,
        f"rm -rf /root/.step /etc/client-tls && mkdir -p /etc/client-tls && "
        f"printf 'LabPkiPass2026!' > /tmp/prov-pass.txt && "
        f"/usr/local/bin/step ca bootstrap --ca-url https://10.29.10.10:9000 --fingerprint {fp} --force >/dev/null && "
        f"cp /root/.step/certs/root_ca.crt /etc/client-tls/root_ca.crt && "
        f"/usr/local/bin/step ca certificate 'client.corp.example' /etc/client-tls/client.crt /etc/client-tls/client.key "
        f"--provisioner netops-jwk --provisioner-password-file /tmp/prov-pass.txt --not-after 24h --force >/dev/null && "
        f"/usr/local/bin/step certificate create 'rogue.evil.example' /etc/client-tls/rogue.crt /etc/client-tls/rogue.key "
        f"--profile self-signed --subtle --no-password --insecure --force >/dev/null",
    )
    time.sleep(1.5)
    print("[5/5] Corp-Client enrolled valid 24h Smallstep client cert + generated rogue test cert!")


if __name__ == "__main__":
    main()
