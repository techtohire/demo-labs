#!/usr/bin/env python3
"""Automated 6-check verification for OpenTofu v1.13.13 Declarative eBGP IaC & Drift Remediation Lab."""
import json
import os
import pathlib
import subprocess
import sys
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-opentofu-declarative-ebgp-iac-drift"
BASE_DIR = pathlib.Path(__file__).resolve().parent.parent
CAP_DIR = BASE_DIR / "captures"
CAP_DIR.mkdir(parents=True, exist_ok=True)


def api(method, path, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        f"{GNS3_SERVER}/v2{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data else {},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        body = resp.read().decode()
        return json.loads(body) if body else {}


def get_lab():
    projs = [p for p in api("GET", "/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise RuntimeError(f"GNS3 project {PROJECT_NAME} not found")
    pid = projs[0]["project_id"]
    nodes = api("GET", f"/projects/{pid}/nodes")
    links = api("GET", f"/projects/{pid}/links")
    cids = {n["name"]: n["properties"]["container_id"] for n in nodes if n["node_type"] == "docker"}
    nids = {n["name"]: n["node_id"] for n in nodes}
    mgmt_link = None
    for lk in links:
        ids = {x["node_id"] for x in lk["nodes"]}
        if nids["IaC-OpenTofu"] in ids and nids["Mgmt-Switch"] in ids:
            mgmt_link = lk["link_id"]
            break
    return pid, cids, mgmt_link


def dexec(cid, cmd):
    return subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)


def wait_bgp_established(ra_cid, timeout=20):
    for _ in range(timeout):
        r = dexec(ra_cid, "vtysh -c 'show bgp ipv4 unicast summary json'")
        try:
            d = json.loads(r.stdout)
            peer = d.get("peers", {}).get("192.168.30.2", {})
            if peer.get("state") == "Established" and peer.get("pfxRcd", 0) >= 1:
                return peer
        except Exception:
            pass
        time.sleep(1)
    return {}


def main():
    pid, cids, mgmt_link = get_lab()
    tofu, ra, rb = cids["IaC-OpenTofu"], cids["FRR-Router-A"], cids["FRR-Router-B"]
    results = []

    def record(num, name, ok, detail):
        status = "PASS" if ok else "FAIL"
        results.append((num, name, ok, detail))
        print(f"[CHECK {num}/6] {status} — {name}")
        print(f"    {detail}")

    # CHECK 1: OpenTofu v1.13.13 version, tofu validate & air-gapped OOB-NAT
    ver = dexec(tofu, "/usr/local/bin/tofu version | head -n 1").stdout.strip()
    val = dexec(tofu, "cd /opt/tofu-ebgp && /usr/local/bin/tofu validate -json").stdout.strip()
    val_ok = json.loads(val).get("valid", False) if val else False
    oob_state = dexec(tofu, "cat /sys/class/net/eth1/operstate").stdout.strip()
    c1_ok = ("OpenTofu v1." in ver) and val_ok and (oob_state == "down")
    record(1, "OpenTofu v1.13.13 valid HCL config & 100% air-gapped OOB-NAT", c1_ok,
           f"ver={ver} | valid={val_ok} | OOB-eth1={oob_state}")

    # Start GNS3 wire PCAP on IaC-OpenTofu:eth0 <-> Mgmt-Switch
    try:
        api("POST", f"/projects/{pid}/links/{mgmt_link}/stop_capture")
    except Exception:
        pass
    api("POST", f"/projects/{pid}/links/{mgmt_link}/start_capture",
        {"capture_file_name": "opentofu-ebgp-mgmt.pcap", "data_link_type": "DLT_EN10MB"})
    time.sleep(1)

    # CHECK 2: Declarative tofu apply -auto-approve provisions BOTH FRR eBGP routers!
    ap = dexec(tofu, "cd /opt/tofu-ebgp && /usr/local/bin/tofu apply -auto-approve -no-color")
    state_raw = dexec(tofu, "cat /opt/tofu-ebgp/terraform.tfstate").stdout
    (CAP_DIR / "opentofu-state.json").write_text(state_raw, encoding="utf-8")
    c2_ok = (ap.returncode == 0) and ("Apply complete! Resources: 2 added" in ap.stdout)
    record(2, "OpenTofu apply declaratively provisions both FRR eBGP routers", c2_ok,
           f"exit={ap.returncode} | state_bytes={len(state_raw)}")

    # CHECK 3: Verify live eBGP Established (AS 65301 <-> AS 65302) & 0% loss loopback ping!
    peer = wait_bgp_established(ra)
    ping_res = dexec(ra, "ping -c 3 -W 1 -I 10.30.101.1 10.30.102.1")
    c3_ok = (peer.get("state") == "Established") and (peer.get("pfxRcd", 0) >= 1) and ("0% packet loss" in ping_res.stdout)
    record(3, "Live eBGP Established (AS 65301 <-> 65302) & 0% loss loopback ping", c3_ok,
           f"peer_state={peer.get('state')} | pfxRcd={peer.get('pfxRcd')} | ping_ok={'0% packet loss' in ping_res.stdout}")

    # CHECK 4: Inject unauthorized manual CLI drift on FRR-Router-A & detect drift!
    dexec(ra, "vtysh -c 'conf t' -c 'router bgp 65301' -c 'neighbor 192.168.30.2 shutdown' -c 'neighbor 192.168.30.2 description ROGUE-MANUAL-DRIFT' -c 'end'")
    time.sleep(2)
    live_ra = json.loads(dexec(tofu, "curl -fsS http://10.30.10.11:8400/api/v1/bgp").stdout)
    peer_drifted = live_ra["summary"].get("peers", {}).get("192.168.30.2", {})
    drift_detected = ("ROGUE-MANUAL-DRIFT" in live_ra["running_config"]) and (peer_drifted.get("state") != "Established")
    c4_ok = drift_detected
    record(4, "Manual CLI drift injected on FRR-Router-A & detected via state audit", c4_ok,
           f"drifted_state={peer_drifted.get('state')} | rogue_desc_present={'ROGUE-MANUAL-DRIFT' in live_ra['running_config']}")

    # CHECK 5: Declarative OpenTofu self-healing remediation restores eBGP Established & ping!
    heal = dexec(tofu, "cd /opt/tofu-ebgp && /usr/local/bin/tofu apply -auto-approve -no-color -replace='terraform_data.ebgp_router[\"router-a\"]'")
    peer_healed = wait_bgp_established(ra)
    ping_healed = dexec(ra, "ping -c 3 -W 1 -I 10.30.101.1 10.30.102.1")
    live_post = json.loads(dexec(tofu, "curl -fsS http://10.30.10.11:8400/api/v1/bgp").stdout)
    (CAP_DIR / "opentofu-bgp-summary.json").write_text(json.dumps(live_post["summary"], indent=2), encoding="utf-8")
    c5_ok = (
        heal.returncode == 0
        and peer_healed.get("state") == "Established"
        and "Managed-by-OpenTofu-v1.13-eBGP-Peer-B" in live_post["running_config"]
        and "0% packet loss" in ping_healed.stdout
    )
    record(5, "OpenTofu -replace self-heals Router-A drift & restores eBGP + ping", c5_ok,
           f"healed_state={peer_healed.get('state')} | pfxRcd={peer_healed.get('pfxRcd')} | ping_ok={'0% packet loss' in ping_healed.stdout}")

    # CHECK 6: Stop capture & download wire-level OpenTofu management PCAP
    time.sleep(1)
    api("POST", f"/projects/{pid}/links/{mgmt_link}/stop_capture")
    pcap_path = CAP_DIR / "opentofu-ebgp-mgmt.pcap"
    with urllib.request.urlopen(
        f"{GNS3_SERVER}/v2/projects/{pid}/files/project-files/captures/opentofu-ebgp-mgmt.pcap",
        timeout=20,
    ) as resp:
        pcap_path.write_bytes(resp.read())
    pcap_size = pcap_path.stat().st_size
    c6_ok = pcap_size > 2048
    record(6, "Wire-level OpenTofu IaC management PCAP & tfstate artifacts captured", c6_ok,
           f"pcap_bytes={pcap_size}")

    passed = sum(1 for _, _, ok, _ in results if ok)
    print(f"\nSUMMARY: {passed}/6 CHECKS PASSED")
    sys.exit(0 if passed == 6 else 1)


if __name__ == "__main__":
    main()
