#!/usr/bin/env python3
"""Automated 6-check verification for ProjectDiscovery naabu v2.8.0 Perimeter Port Exposure Audit lab."""
import json
import os
import pathlib
import subprocess
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-naabu-perimeter-port-exposure-audit"
BASE_DIR = pathlib.Path(__file__).resolve().parent.parent
CAP_DIR = BASE_DIR / "captures"
CAP_DIR.mkdir(parents=True, exist_ok=True)
SCAN_PORTS = "22,80,443,3306,5432,6379,8080,9200"


def api(path, method="GET", data=None):
    body = json.dumps(data).encode() if data is not None else None
    headers = {"Content-Type": "application/json"} if body is not None else {}
    req = urllib.request.Request(f"{GNS3_SERVER}/v2{path}", data=body, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read()
        return json.loads(raw.decode()) if raw else {}


def dexec(cid, cmd, check=True):
    res = subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)
    if check and res.returncode != 0:
        raise RuntimeError(f"Command failed:\nCMD: {cmd}\nOUT: {res.stdout}\nERR: {res.stderr}")
    return res.returncode, res.stdout.strip(), res.stderr.strip()


def parse_naabu_jsonl(text):
    found = set()
    for line in text.splitlines():
        line = line.strip()
        if not line or not line.startswith("{"):
            continue
        obj = json.loads(line)
        host = obj.get("ip") or obj.get("host")
        port = int(obj["port"])
        found.add((host, port))
    return sorted(found)


def main():
    projs = [p for p in api("/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise RuntimeError(f"Project {PROJECT_NAME} not found.")
    pid = projs[0]["project_id"]
    nodes = api(f"/projects/{pid}/nodes")
    by_name = {n["name"]: n for n in nodes}
    cids = {k: v["properties"]["container_id"] for k, v in by_name.items() if v["node_type"] == "docker"}

    aud_cid = cids["Sec-Auditor"]
    fw_cid = cids["Edge-FRR-FW"]
    passed = 0

    # Find Sec-Auditor <-> Edge-FRR-FW link for wire PCAP
    links = api(f"/projects/{pid}/links")
    cap_link_id = None
    aud_nid = by_name["Sec-Auditor"]["node_id"]
    fw_nid = by_name["Edge-FRR-FW"]["node_id"]
    for lk in links:
        nids = {ep["node_id"] for ep in lk["nodes"]}
        if nids == {aud_nid, fw_nid}:
            cap_link_id = lk["link_id"]
            break

    # CHECK 1: naabu v2.8.0 binary & 100% air-gapped OOB-NAT down
    _, ver_out, ver_err = dexec(aud_cid, "/usr/local/bin/naabu -version 2>&1", check=False)
    ver_line = next((l for l in (ver_out + "\n" + ver_err).splitlines() if "Version" in l or "2.8" in l), ver_out[:60])
    _, eth1_state, _ = dexec(aud_cid, "cat /sys/class/net/eth1/operstate 2>/dev/null || echo down", check=False)
    c1 = ("2.8" in (ver_out + ver_err)) and (eth1_state.strip() == "down")
    print(f"[CHECK 1/6] {'PASS' if c1 else 'FAIL'} — ProjectDiscovery naabu v2.8.0 ready & 100% air-gapped OOB-NAT")
    print(f"    ver={ver_line.strip()} | OOB-eth1={eth1_state.strip()}")
    if c1:
        passed += 1

    # Start native GNS3 wire capture on Sec-Auditor <-> Edge-FRR-FW
    cap_file = "naabu-perimeter-audit.pcap"
    if cap_link_id:
        try:
            api(f"/projects/{pid}/links/{cap_link_id}/stop_capture", method="POST")
        except Exception:
            pass
        api(
            f"/projects/{pid}/links/{cap_link_id}/start_capture",
            method="POST",
            data={"capture_file_name": cap_file, "data_link_type": "DLT_EN10MB"},
        )
        time.sleep(0.5)

    # CHECK 2: Phase 1 permissive firewall baseline — naabu discovers all 6 exposed ports across DMZ & Internal-DB
    dexec(fw_cid, "sh /usr/local/bin/fw_policy.sh permissive")
    _, p1_out, _ = dexec(
        aud_cid,
        f"/usr/local/bin/naabu -l /opt/naabu-audit/targets.txt -p {SCAN_PORTS} -s c -json -silent -timeout 800 -retries 1",
    )
    (CAP_DIR / "naabu-phase1-exposed.jsonl").write_text(p1_out + "\n")
    p1_ports = parse_naabu_jsonl(p1_out)
    expected_p1 = sorted([
        ("172.16.31.10", 80),
        ("172.16.31.10", 443),
        ("172.16.31.10", 6379),
        ("172.16.31.10", 8080),
        ("10.31.20.10", 5432),
        ("10.31.20.10", 9200),
    ])
    c2 = p1_ports == expected_p1
    print(f"[CHECK 2/6] {'PASS' if c2 else 'FAIL'} — Phase 1 permissive audit catches all 6/6 shadow DMZ & Internal-DB ports")
    print(f"    phase1_count={len(p1_ports)} | discovered={p1_ports}")
    if c2:
        passed += 1

    # CHECK 3: Apply hardened least-privilege iptables-nft policy on Edge-FRR-FW
    _, fw_msg, _ = dexec(fw_cid, "sh /usr/local/bin/fw_policy.sh hardened")
    _, fw_rules, _ = dexec(fw_cid, "iptables-nft -L FORWARD -n")
    c3 = ("policy DROP" in fw_rules) and ("dpt:80" in fw_rules) and ("dpt:443" in fw_rules)
    print(f"[CHECK 3/6] {'PASS' if c3 else 'FAIL'} — Edge-FRR-FW hardened least-privilege policy applied (ALLOW 80,443; DROP rest)")
    print(f"    policy_status={fw_msg}")
    if c3:
        passed += 1

    # CHECK 4: Phase 2 hardened re-scan — naabu proves 6 -> 2 allowed ports (100% shadow/DB exposure cut!)
    _, p2_out, _ = dexec(
        aud_cid,
        f"/usr/local/bin/naabu -l /opt/naabu-audit/targets.txt -p {SCAN_PORTS} -s c -json -silent -timeout 800 -retries 1",
    )
    (CAP_DIR / "naabu-phase2-hardened.jsonl").write_text(p2_out + "\n")
    p2_ports = parse_naabu_jsonl(p2_out)
    expected_p2 = [("172.16.31.10", 80), ("172.16.31.10", 443)]
    eliminated = sorted(set(p1_ports) - set(p2_ports))
    c4 = (p2_ports == expected_p2) and (len(eliminated) == 4)
    print(f"[CHECK 4/6] {'PASS' if c4 else 'FAIL'} — Phase 2 hardened re-scan cuts exposure 6 -> 2 allowed ports (100% shadow/DB blocked)")
    print(f"    phase2_count={len(p2_ports)} | remaining={p2_ports} | eliminated={eliminated}")
    if c4:
        passed += 1

    # CHECK 5: Verify Edge-FRR-FW kernel DROP packet counters & healthy allowed HTTP :80 service
    _, http_resp, _ = dexec(aud_cid, "curl -fsS --max-time 3 http://172.16.31.10:80/")
    _, fw_counters, _ = dexec(fw_cid, "iptables-nft -L FORWARD -v -n")
    (CAP_DIR / "edge-fw-counters.txt").write_text(fw_counters + "\n")
    drop_pkts = 0
    for line in fw_counters.splitlines():
        parts = line.split()
        if len(parts) >= 3 and parts[2] == "DROP" and parts[0].isdigit():
            drop_pkts += int(parts[0])
    c5 = ("DMZ_PUBLIC_WEB_PORT_80_OK" in http_resp) and (drop_pkts >= 4)
    print(f"[CHECK 5/6] {'PASS' if c5 else 'FAIL'} — Allowed HTTP :80 healthy & Edge-FRR-FW kernel DROP counters verified")
    print(f"    http80={http_resp.strip()} | fw_drop_packets={drop_pkts}")
    if c5:
        passed += 1

    # CHECK 6: Stop wire capture & archive PCAP + exposure diff JSON
    pcap_bytes = 0
    if cap_link_id:
        time.sleep(0.5)
        api(f"/projects/{pid}/links/{cap_link_id}/stop_capture", method="POST")
        time.sleep(0.5)
        url = f"{GNS3_SERVER}/v2/projects/{pid}/files/project-files/captures/{cap_file}"
        with urllib.request.urlopen(url, timeout=30) as resp:
            pcap_data = resp.read()
        (CAP_DIR / cap_file).write_bytes(pcap_data)
        pcap_bytes = len(pcap_data)

    diff = {
        "tool": "projectdiscovery/naabu v2.8.0",
        "scan_ports": SCAN_PORTS,
        "phase1_exposed": [f"{h}:{p}" for h, p in p1_ports],
        "phase2_hardened": [f"{h}:{p}" for h, p in p2_ports],
        "eliminated_shadow_ports": [f"{h}:{p}" for h, p in eliminated],
        "shadow_port_reduction_pct": 100.0 if len(eliminated) == 4 else 0.0,
        "edge_fw_drop_packets": drop_pkts,
        "pcap_bytes": pcap_bytes,
    }
    (CAP_DIR / "naabu-exposure-diff.json").write_text(json.dumps(diff, indent=2) + "\n")
    c6 = pcap_bytes >= 2000
    print(f"[CHECK 6/6] {'PASS' if c6 else 'FAIL'} — Wire-level naabu audit PCAP & before/after JSON diff captured")
    print(f"    pcap_bytes={pcap_bytes}")
    if c6:
        passed += 1

    print(f"\nSUMMARY: {passed}/6 CHECKS PASSED")
    if passed != 6:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
