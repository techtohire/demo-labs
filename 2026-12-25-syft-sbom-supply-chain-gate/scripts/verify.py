#!/usr/bin/env python3
"""scripts/verify.py — 6-Test End-to-End Verification for Anchore Syft v1.58.0 SBOM Supply-Chain Gate Lab (Demo #75)."""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-syft-sbom-supply-chain-gate")
DEMO_DIR = Path(__file__).resolve().parent.parent
CAP_DIR = DEMO_DIR / "captures"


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


def dexec(cid: str, cmd: str) -> tuple[int, str]:
    res = subprocess.run(["docker", "exec", cid, "sh", "-lc", cmd], capture_output=True, text=True)
    return res.returncode, (res.stdout + res.stderr).strip()


def main():
    CAP_DIR.mkdir(parents=True, exist_ok=True)
    projs = [p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise RuntimeError(f"Project {PROJECT_NAME} not found.")
    pid = projs[0]["project_id"]
    nodes = {n["name"]: n for n in api("GET", f"/v2/projects/{pid}/nodes")}
    cids = {k: nodes[k]["properties"]["container_id"] for k in ("Build-Runner", "Edge-FRR-FW", "Release-Gate-Hub", "WAN-Untrusted")}

    results = []
    log_lines = ["=== Anchore Syft v1.58.0 DevSecOps SBOM Supply-Chain Gate Verification (Demo #75) ==="]

    def rec(tid: str, ok: bool, detail: str):
        tag = "PASS" if ok else "FAIL"
        line = f"[{tag}] {tid}: {detail}"
        print(line)
        log_lines.append(line)
        results.append(ok)

    # Reset firewall counters & audit ledger
    dexec(cids["Edge-FRR-FW"], "/etc/edge-firewall.sh")
    dexec(cids["Release-Gate-Hub"], "rm -f /var/log/sbom-gate-ledger.jsonl")

    # Start packet-buffered tcpdump on Edge-FRR-FW eth1 (:8080 wire)
    dexec(cids["Edge-FRR-FW"], "killall tcpdump 2>/dev/null || true")
    dexec(cids["Edge-FRR-FW"], "rm -f /tmp/syft-gate.pcap && nohup tcpdump -U -i eth1 -w /tmp/syft-gate.pcap tcp port 8080 >/dev/null 2>&1 </dev/null &")
    time.sleep(1.0)

    # TEST 1: Edge-FRR-FW drops WAN-Untrusted direct access to Release-Gate-Hub :8080
    rc_wan, _ = dexec(cids["WAN-Untrusted"], "nc -z -w 2 172.16.77.10 8080")
    _, fw_line = dexec(cids["Edge-FRR-FW"], "iptables-nft -L FORWARD -v -n | grep '172.16.77.10' | grep DROP | head -n1")
    drop_pkts = int(fw_line.split()[0]) if fw_line and fw_line.split()[0].isdigit() else 0
    t1_ok = rc_wan != 0 and drop_pkts >= 1
    rec("T1_EDGE_FW_BLOCKS_WAN_GATE", t1_ok, f"wan_rc={rc_wan}, fw_drop_pkts={drop_pkts}")

    # TEST 2: Syft v1.58.0 generates valid CycloneDX 1.6 & SPDX 2.3 SBOMs on Build-Runner
    rc_v1, out_v1 = dexec(
        cids["Build-Runner"],
        "python3 /usr/local/bin/submit_sbom.py release-v1-uncompliant /opt/builds/release-v1-uncompliant /tmp/v1-cdx.json /tmp/v1-spdx.json",
    )
    subprocess.run(["docker", "cp", f"{cids['Build-Runner']}:/tmp/v1-cdx.json", str(CAP_DIR / "release-v1-cyclonedx.json")], check=True)
    subprocess.run(["docker", "cp", f"{cids['Build-Runner']}:/tmp/v1-spdx.json", str(CAP_DIR / "release-v1-spdx.json")], check=True)
    cdx_v1 = json.loads((CAP_DIR / "release-v1-cyclonedx.json").read_text())
    spdx_v1 = json.loads((CAP_DIR / "release-v1-spdx.json").read_text())
    cdx_comps = {c.get("name", "").lower(): c.get("version") for c in cdx_v1.get("components", [])}
    t2_ok = (
        cdx_v1.get("bomFormat") == "CycloneDX"
        and len(cdx_comps) >= 4
        and cdx_comps.get("pyyaml") == "3.13"
        and str(spdx_v1.get("spdxVersion", "")).startswith("SPDX-2.3")
        and len(spdx_v1.get("packages", [])) >= 4
    )
    rec(
        "T2_SYFT_DUAL_SBOM_GENERATION",
        t2_ok,
        f"cdx_spec={cdx_v1.get('specVersion')}, cdx_components={len(cdx_comps)}, spdx_ver={spdx_v1.get('spdxVersion')}, spdx_pkgs={len(spdx_v1.get('packages', []))}",
    )

    # TEST 3: Release-Gate-Hub rejects unauthenticated POST (401) & non-compliant v1 CycloneDX SBOM (403)
    _, unauth_code = dexec(cids["Build-Runner"], "curl -s -o /dev/null -w '%{http_code}' -X POST http://172.16.77.10:8080/api/v1/sbom/evaluate -d '{}'")
    jv1 = json.loads(out_v1) if out_v1.startswith("{") else {}
    v1_status = jv1.get("http_status")
    v1_resp = jv1.get("gate_response", {})
    v1_viols = v1_resp.get("violations", [])
    t3_ok = (
        unauth_code.strip() == "401"
        and rc_v1 != 0
        and v1_status == 403
        and v1_resp.get("decision") == "DENIED"
        and any(str(v.get("package", "")).lower() == "pyyaml" and v.get("version") == "3.13" for v in v1_viols)
    )
    rec("T3_GATE_REJECTS_UNAUTH_AND_V1_PYYAML", t3_ok, f"unauth_http={unauth_code.strip()}, v1_http={v1_status}, decision={v1_resp.get('decision')}, violations={len(v1_viols)}")

    # TEST 4: Syft scans hardened release-v2-hardened (PyYAML==6.0.2) -> Gate approves HTTP 200 with SHA-256 digest
    rc_v2, out_v2 = dexec(
        cids["Build-Runner"],
        "python3 /usr/local/bin/submit_sbom.py release-v2-hardened /opt/builds/release-v2-hardened /tmp/v2-cdx.json /tmp/v2-spdx.json",
    )
    subprocess.run(["docker", "cp", f"{cids['Build-Runner']}:/tmp/v2-cdx.json", str(CAP_DIR / "release-v2-cyclonedx.json")], check=True)
    jv2 = json.loads(out_v2) if out_v2.startswith("{") else {}
    v2_status = jv2.get("http_status")
    v2_resp = jv2.get("gate_response", {})
    t4_ok = (
        rc_v2 == 0
        and v2_status == 200
        and v2_resp.get("decision") == "APPROVED"
        and v2_resp.get("violations") == []
        and len(str(v2_resp.get("sbom_sha256", ""))) == 64
    )
    rec("T4_HARDENED_V2_APPROVED_200", t4_ok, f"v2_http={v2_status}, decision={v2_resp.get('decision')}, sha256={str(v2_resp.get('sbom_sha256', ''))[:16]}...")

    # TEST 5: Audit ledger confirms 1 DENIED (v1), 1 APPROVED (v2), and 0 WAN-Untrusted records
    rc_led, out_led = dexec(cids["Build-Runner"], "curl -sf -H 'Authorization: Bearer syft-lab-gate-token-77' http://172.16.77.10:8080/api/v1/sbom/ledger")
    (CAP_DIR / "sbom-gate-ledger.json").write_text(out_led + "\n")
    jled = json.loads(out_led) if rc_led == 0 else {}
    entries = jled.get("entries", [])
    denied_cnt = sum(1 for e in entries if e.get("decision") == "DENIED")
    approved_cnt = sum(1 for e in entries if e.get("decision") == "APPROVED")
    wan_cnt = sum(1 for e in entries if e.get("client_ip") == "10.77.30.10")
    t5_ok = rc_led == 0 and denied_cnt == 1 and approved_cnt == 1 and wan_cnt == 0
    rec("T5_AUDIT_LEDGER_ZERO_WAN_FORGERY", t5_ok, f"entries={len(entries)}, denied={denied_cnt}, approved={approved_cnt}, wan_forgeries={wan_cnt}")

    # TEST 6: Flush & verify live routed TCP/8080 CycloneDX SBOM PCAP on Edge-FRR-FW eth1
    time.sleep(1.0)
    dexec(cids["Edge-FRR-FW"], "killall -INT tcpdump 2>/dev/null || true")
    time.sleep(0.5)
    pcap_local = CAP_DIR / "syft-sbom-gate.pcap"
    subprocess.run(["docker", "cp", f"{cids['Edge-FRR-FW']}:/tmp/syft-gate.pcap", str(pcap_local)], check=True)
    _, pcap_cnt_str = dexec(cids["Edge-FRR-FW"], "tcpdump -nn -r /tmp/syft-gate.pcap 2>/dev/null | wc -l")
    _, wan_wire_str = dexec(cids["Edge-FRR-FW"], "tcpdump -nn -r /tmp/syft-gate.pcap host 10.77.30.10 2>/dev/null | wc -l")
    pcap_pkts = int(pcap_cnt_str.strip()) if pcap_cnt_str.strip().isdigit() else 0
    wan_wire = int(wan_wire_str.strip()) if wan_wire_str.strip().isdigit() else 0
    pcap_bytes = pcap_local.stat().st_size if pcap_local.exists() else 0
    has_cdx_wire = b"CycloneDX" in pcap_local.read_bytes()
    t6_ok = pcap_pkts >= 20 and pcap_bytes > 5000 and has_cdx_wire and wan_wire == 0
    rec("T6_WIRE_PCAP_SBOM_EXCHANGE", t6_ok, f"pcap={pcap_local.name}, bytes={pcap_bytes}, tcp_8080_pkts={pcap_pkts}, cdx_seen={has_cdx_wire}, wan_wire_pkts={wan_wire}")

    passed = sum(results)
    total = len(results)
    summary = f"=== SUMMARY: {passed}/{total} TESTS PASSED ==="
    print(summary)
    log_lines.append(summary)
    (CAP_DIR / "verify-output.txt").write_text("\n".join(log_lines) + "\n")
    sys.exit(0 if passed == total else 1)


if __name__ == "__main__":
    main()
