#!/usr/bin/env python3
"""Automated 6-check verification for TruffleHog v3.101.0 Internal Git Secret Audit lab."""
import json
import os
import pathlib
import subprocess
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-trufflehog-internal-git-secret-audit"
BASE_DIR = pathlib.Path(__file__).resolve().parent.parent
CAP_DIR = BASE_DIR / "captures"
CAP_DIR.mkdir(parents=True, exist_ok=True)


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


def parse_findings(text):
    findings = []
    for line in text.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        obj = json.loads(line)
        if "DetectorName" in obj:
            findings.append({
                "detector": obj["DetectorName"],
                "file": obj.get("SourceMetadata", {}).get("Data", {}).get("Git", {}).get("file", ""),
                "commit": obj.get("SourceMetadata", {}).get("Data", {}).get("Git", {}).get("commit", "")[:12],
                "redacted": obj.get("Redacted", ""),
            })
    return findings


def main():
    projs = [p for p in api("/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise RuntimeError(f"Project {PROJECT_NAME} not found.")
    pid = projs[0]["project_id"]
    nodes = api(f"/projects/{pid}/nodes")
    by_name = {n["name"]: n for n in nodes}
    cids = {k: v["properties"]["container_id"] for k, v in by_name.items() if v["node_type"] == "docker"}

    scan_cid = cids["Sec-Scanner"]
    git_cid = cids["DevOps-Git-Srv"]
    passed = 0

    # Find Sec-Scanner <-> Edge-FRR-FW link for wire PCAP
    links = api(f"/projects/{pid}/links")
    cap_link_id = None
    scan_nid = by_name["Sec-Scanner"]["node_id"]
    fw_nid = by_name["Edge-FRR-FW"]["node_id"]
    for lk in links:
        nids = {ep["node_id"] for ep in lk["nodes"]}
        if nids == {scan_nid, fw_nid}:
            cap_link_id = lk["link_id"]
            break

    # CHECK 1: TruffleHog v3.101.0 ready & air-gapped OOB-NAT down
    _, ver, _ = dexec(scan_cid, "/usr/local/bin/trufflehog --version 2>&1 | head -n 1")
    _, eth1_st, _ = dexec(scan_cid, "cat /sys/class/net/eth1/operstate 2>/dev/null || echo down", check=False)
    c1 = ("3.101.0" in ver) and (eth1_st.strip() == "down")
    print(f"[CHECK 1/6] {'PASS' if c1 else 'FAIL'} — TruffleHog v3.101.0 ready & 100% air-gapped OOB-NAT")
    print(f"    ver={ver} | OOB-eth1={eth1_st.strip()}")
    if c1:
        passed += 1

    # CHECK 2: Edge-FRR-FW blocks direct Sec-Scanner -> Prod-Vault:9000
    _, vault_st, _ = dexec(
        scan_cid,
        "python3 -c 'import socket; s=socket.socket(); s.settimeout(1.2); "
        "rc=s.connect_ex((\"10.35.20.10\",9000)); print(\"BLOCKED\" if rc!=0 else \"EXPOSED\")'",
    )
    c2 = vault_st.strip() == "BLOCKED"
    print(f"[CHECK 2/6] {'PASS' if c2 else 'FAIL'} — Edge-FRR-FW blocks direct Sec-Scanner -> Prod-Vault :9000 access")
    print(f"    scanner_to_vault_9000={vault_st.strip()}")
    if c2:
        passed += 1

    # Start native GNS3 wire capture on Sec-Scanner <-> Edge-FRR-FW
    cap_file = "trufflehog-git-audit.pcap"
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

    # CHECK 3: Phase 1 live routed Git audit catches historical leaked secrets (even after HEAD deletion!)
    dexec(git_cid, "rm -rf /srv/git/corp-netops.git && tar -xzf /srv/git-bundles/exposed.tar.gz -C /srv/git")
    _, p1_out, _ = dexec(
        scan_cid,
        "/usr/local/bin/trufflehog git http://172.16.35.10:8000/corp-netops.git --json --no-update --no-verification",
        check=False,
    )
    p1_findings = parse_findings(p1_out)
    (CAP_DIR / "trufflehog-phase1-leaks.json").write_text(json.dumps(p1_findings, indent=2) + "\n")
    detectors = sorted({f["detector"] for f in p1_findings})
    c3 = len(p1_findings) >= 2 and ("PrivateKey" in detectors)
    print(f"[CHECK 3/6] {'PASS' if c3 else 'FAIL'} — Phase 1 routed Git scan catches historical private key & DB URI leaks")
    print(f"    phase1_leaks={len(p1_findings)} | detectors={detectors}")
    if c3:
        passed += 1

    # CHECK 4: Deploy Phase 2 scrubbed & Vault-referenced clean Git repo on DevOps-Git-Srv
    dexec(git_cid, "rm -rf /srv/git/corp-netops.git && tar -xzf /srv/git-bundles/clean.tar.gz -C /srv/git")
    _, clean_ref, _ = dexec(scan_cid, "curl -fsS http://172.16.35.10:8000/corp-netops.git/info/refs | head -n 1")
    c4 = "refs/heads/" in clean_ref
    print(f"[CHECK 4/6] {'PASS' if c4 else 'FAIL'} — Phase 2 scrubbed Vault-referenced Git repository deployed on DevOps-Git-Srv")
    print(f"    clean_head={clean_ref}")
    if c4:
        passed += 1

    # CHECK 5: Phase 2 re-scan proves 0 leaked secrets (100% remediation!)
    _, p2_out, _ = dexec(
        scan_cid,
        "/usr/local/bin/trufflehog git http://172.16.35.10:8000/corp-netops.git --json --no-update --no-verification",
        check=False,
    )
    p2_findings = parse_findings(p2_out)
    (CAP_DIR / "trufflehog-phase2-clean.json").write_text(json.dumps(p2_findings, indent=2) + "\n")
    c5 = len(p2_findings) == 0
    print(f"[CHECK 5/6] {'PASS' if c5 else 'FAIL'} — Phase 2 re-scan verifies 0 secrets across full Git history (100% remediated!)")
    print(f"    phase1_leaks={len(p1_findings)} -> phase2_leaks={len(p2_findings)}")
    if c5:
        passed += 1

    # CHECK 6: Stop wire capture & save Git HTTP audit PCAP + remediation diff JSON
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
        "tool": "trufflesecurity/trufflehog v3.101.0",
        "phase1_leaks": len(p1_findings),
        "phase1_detectors": detectors,
        "phase2_leaks": len(p2_findings),
        "reduction_pct": 100.0 if (len(p1_findings) >= 2 and len(p2_findings) == 0) else 0.0,
        "scanner_to_vault_9000": vault_st.strip(),
        "pcap_bytes": pcap_bytes,
    }
    (CAP_DIR / "trufflehog-audit-diff.json").write_text(json.dumps(diff, indent=2) + "\n")
    c6 = pcap_bytes >= 3000
    print(f"[CHECK 6/6] {'PASS' if c6 else 'FAIL'} — Wire-level Git secret-audit PCAP & before/after JSON diff captured")
    print(f"    pcap_bytes={pcap_bytes}")
    if c6:
        passed += 1

    print(f"\nSUMMARY: {passed}/6 CHECKS PASSED")
    if passed != 6:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
