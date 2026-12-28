#!/usr/bin/env python3
"""scripts/setup_lab.py — Provisions SOPS v3.13.3, Age v1.4.0, GitOps Hub, separation-of-duties FW & air-gap teardown."""
import json
import os
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-sops-age-gitops-secrets-encryption-pipeline")
DEMO_DIR = Path(__file__).resolve().parent.parent
SOPS_VERSION = os.environ.get("SOPS_VERSION", "v3.13.3")
AGE_VERSION = os.environ.get("AGE_VERSION", "v1.4.0")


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


def install_sops_and_age(cid: str, need_age: bool = False):
    chk = subprocess.run(["docker", "exec", cid, "sh", "-lc", "test -x /usr/local/bin/sops"], capture_output=True)
    if chk.returncode != 0:
        dexec(cid, "ip route del default 2>/dev/null || true; ip link set eth1 up && udhcpc -i eth1 -n -q -t 10 >/dev/null 2>&1 || true")
        dexec(cid, "echo 'nameserver 1.1.1.1' > /etc/resolv.conf")
        dexec(
            cid,
            f"mkdir -p /usr/local/bin && "
            f"curl -fsSL -o /usr/local/bin/sops https://github.com/getsops/sops/releases/download/{SOPS_VERSION}/sops-{SOPS_VERSION}.linux.amd64 && "
            f"chmod +x /usr/local/bin/sops",
        )
    if need_age:
        chk_a = subprocess.run(["docker", "exec", cid, "sh", "-lc", "test -x /usr/local/bin/age-keygen"], capture_output=True)
        if chk_a.returncode != 0:
            dexec(cid, "ip route del default 2>/dev/null || true; ip link set eth1 up && udhcpc -i eth1 -n -q -t 10 >/dev/null 2>&1 || true")
            dexec(cid, "echo 'nameserver 1.1.1.1' > /etc/resolv.conf")
            dexec(
                cid,
                f"mkdir -p /tmp/age-dl && "
                f"curl -fsSL https://github.com/FiloSottile/age/releases/download/{AGE_VERSION}/age-{AGE_VERSION}-linux-amd64.tar.gz "
                f"| tar -xz -C /tmp/age-dl && mv /tmp/age-dl/age/age /tmp/age-dl/age/age-keygen /usr/local/bin/ && rm -rf /tmp/age-dl",
            )


def main():
    projs = [p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise RuntimeError(f"Project {PROJECT_NAME} not found. Run scripts/build_gns3_lab.py first.")
    pid = projs[0]["project_id"]
    api("POST", f"/v2/projects/{pid}/open")
    for n in api("GET", f"/v2/projects/{pid}/nodes"):
        if n.get("status") != "started":
            api("POST", f"/v2/projects/{pid}/nodes/{n['node_id']}/start")
    time.sleep(3)

    nodes = {n["name"]: n for n in api("GET", f"/v2/projects/{pid}/nodes")}
    cids = {k: nodes[k]["properties"]["container_id"] for k in ("Dev-Workstation", "Edge-FRR-FW", "GitOps-Artifact-Hub", "Prod-Deployer")}
    print("[setup] Nodes started:", {k: v[:12] for k, v in cids.items()})

    # 1. Provision packages + SOPS v3.13.3 + Age v1.4.0 via temporary OOB NAT
    provision_pkgs(cids["Edge-FRR-FW"], "eth3", "command -v tcpdump", "tcpdump")
    provision_pkgs(cids["Dev-Workstation"], "eth1", "command -v curl", "curl")
    provision_pkgs(cids["Prod-Deployer"], "eth1", "command -v curl && command -v tar", "curl tar")
    install_sops_and_age(cids["Dev-Workstation"], need_age=False)
    install_sops_and_age(cids["Prod-Deployer"], need_age=True)
    print("[setup] SOPS v3.13.3, Age v1.4.0, curl, and tcpdump provisioned cleanly.")

    # 2. Tear down OOB interfaces for strict air-gap
    dexec(cids["Edge-FRR-FW"], "ip link set eth3 down; ip addr flush dev eth3")
    for n in ("Dev-Workstation", "GitOps-Artifact-Hub", "Prod-Deployer"):
        dexec(cids[n], "ip link set eth1 down; ip addr flush dev eth1")

    # 3. Configure routed lab IPs & default gateways
    dexec(
        cids["Edge-FRR-FW"],
        "ip addr flush dev eth0; ip addr flush dev eth1; ip addr flush dev eth2; "
        "ip addr add 10.73.10.1/24 dev eth0 && ip link set eth0 up && "
        "ip addr add 172.16.73.1/24 dev eth1 && ip link set eth1 up && "
        "ip addr add 10.73.30.1/24 dev eth2 && ip link set eth2 up",
    )
    dexec(cids["Dev-Workstation"], "ip addr flush dev eth0; ip addr add 10.73.10.10/24 dev eth0 && ip link set eth0 up && ip route replace default via 10.73.10.1")
    dexec(cids["GitOps-Artifact-Hub"], "ip addr flush dev eth0; ip addr add 172.16.73.10/24 dev eth0 && ip link set eth0 up && ip route replace default via 172.16.73.1")
    dexec(cids["Prod-Deployer"], "ip addr flush dev eth0; ip addr add 10.73.30.10/24 dev eth0 && ip link set eth0 up && ip route replace default via 10.73.30.1")

    # 4. Deploy Edge-FRR-FW policy
    dcp(DEMO_DIR / "configs" / "edge-firewall.sh", cids["Edge-FRR-FW"], "/etc/edge-firewall.sh")
    dexec(cids["Edge-FRR-FW"], "chmod +x /etc/edge-firewall.sh && /etc/edge-firewall.sh")

    # 5. Generate Age keypair strictly on Prod-Deployer; give ONLY public recipient key (age1...) to Dev-Workstation!
    dexec(cids["Prod-Deployer"], "mkdir -p /etc/sops && chmod 700 /etc/sops && rm -f /etc/sops/age.key && age-keygen -o /etc/sops/age.key 2>/dev/null && chmod 600 /etc/sops/age.key")
    age_pub = dexec(cids["Prod-Deployer"], "grep '^# public key:' /etc/sops/age.key | awk '{print $4}'")
    dexec(cids["Dev-Workstation"], f"mkdir -p /etc/sops && echo '{age_pub}' > /etc/sops/age.pub")
    dcp(DEMO_DIR / "configs" / "secrets-template.yaml", cids["Dev-Workstation"], "/tmp/secrets-plain.yaml")

    # 6. Start GitOps-Artifact-Hub (:8080) & lightweight Prod-Deployer sentinel (:9090) for T1 FW drop proof
    dcp(DEMO_DIR / "configs" / "gitops_hub.py", cids["GitOps-Artifact-Hub"], "/usr/local/bin/gitops_hub.py")
    dexec(cids["GitOps-Artifact-Hub"], "killall python3 2>/dev/null || true")
    dexec(cids["GitOps-Artifact-Hub"], "rm -rf /tmp/gitops-store && nohup python3 /usr/local/bin/gitops_hub.py >/dev/null 2>&1 </dev/null &")

    ver_sops = dexec(cids["Prod-Deployer"], "sops --version 2>/dev/null | head -n1")
    ver_age = dexec(cids["Prod-Deployer"], "age-keygen --version")
    print(f"[setup] {ver_sops} + Age {ver_age} (pub={age_pub[:18]}...) live & air-gapped!")


if __name__ == "__main__":
    main()
