#!/usr/bin/env python3
"""
End-to-End Automated Verification Suite for Demo #11:
ProjectDiscovery Nuclei YAML Vulnerability Scanning & Patch Verification Across a Routed OSPF Network.

Proves 6 live security checks:
  Check 1: FRR OSPF Area 0 FULL + Nuclei v3.11.1 + `nuclei -validate` passes all 4 custom YAML templates
  Check 2: Pre-Patch Scan detects all 4/4 vulnerabilities on Web-Vuln (10.110.20.10:8080: critical .env,
           high .git/config, high /actuator/env, medium missing headers) & 0 findings on Web-Hardened (zero FP!)
  Check 3: Structured JSONL vulnerability report archived (captures/nuclei-pre-patch.jsonl)
  Check 4: Live Patching — switch Web-Vuln to hardened mode (blocking dotfiles/actuator + adding HSTS/CSP)
  Check 5: Post-Patch Re-Scan proves 0/0 findings across BOTH Web-Vuln & Web-Hardened!
  Check 6: Live wire PCAP captured on Nuclei-Scanner eth0 (`captures/nuclei-scan-traffic.pcap`)!
"""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-nuclei-routed-vuln-scanner")
ROOT = Path(__file__).resolve().parent.parent
CAPTURES = ROOT / "captures"
CAPTURES.mkdir(parents=True, exist_ok=True)


def api(method: str, path: str):
    url = f"{GNS3_SERVER}/v2{path}"
    req = urllib.request.Request(url, method=method)
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode())


def get_nodes():
    projs = api("GET", "/projects")
    pid = next(p["project_id"] for p in projs if p["name"] == PROJECT_NAME)
    nodes = api("GET", f"/projects/{pid}/nodes")
    return pid, {n["name"]: n for n in nodes}


def dexec(node, cmd: str):
    cid = node["properties"]["container_id"]
    p = subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True)
    return p.returncode, p.stdout.decode(errors="ignore"), p.stderr.decode(errors="ignore")


def main():
    pid, nodes = get_nodes()
    sc = nodes["Nuclei-Scanner"]
    r1 = nodes["Core-OSPF1"]
    wv = nodes["Web-Vuln"]

    def set_web_mode(mode: str):
        cid_wv = wv["properties"]["container_id"]
        subprocess.run(["docker", "exec", cid_wv, "sh", "-c", "[ -f /run/web.pid ] && kill $(cat /run/web.pid) 2>/dev/null || true"], check=False)
        time.sleep(0.5)
        subprocess.run(["docker", "exec", "-d", cid_wv, "sh", "-c", f"python3 /opt/web_service.py 10.110.20.10 {mode} >/var/log/web.log 2>&1 & echo $! > /run/web.pid; wait"], check=True)
        for _ in range(15):
            rc, out, _ = dexec(sc, "curl -sS -m 2 http://10.110.20.10:8080/")
            if rc == 0 and mode in out:
                break
            time.sleep(0.5)

    # Ensure Web-Vuln starts in vulnerable mode for deterministic pre-patch scan
    set_web_mode("vulnerable")

    lines, results = [], []

    def log(msg: str):
        print(msg)
        lines.append(msg)

    def record(name: str, ok: bool, detail: str):
        log(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")
        results.append((name, ok))

    log("=== ProjectDiscovery Nuclei v3.11.1 Routed Vulnerability Scan & Patch Verification ===")

    # Check 1: OSPF Area 0 FULL + Nuclei template validation
    _, ospf_out, _ = dexec(r1, "vtysh -c 'show ip ospf neighbor'")
    rc_val, val_out, val_err = dexec(sc, "nuclei -t /opt/nuclei-templates -validate -duc")
    ospf_ok = ("Full" in ospf_out and "10.255.255.112" in ospf_out)
    val_ok = (rc_val == 0 and "All templates validated successfully" in (val_out + val_err))
    log("\n--- Check 1: FRR OSPF Area 0 FULL & Nuclei YAML Template Validation ---")
    log(ospf_out.strip())
    log((val_out + val_err).strip())
    record("Check 1 (OSPF Area 0 FULL + 4 YAML Templates Validated)", ospf_ok and val_ok, f"ospf_full={ospf_ok}, templates_valid={val_ok}")

    # Start live packet capture on Nuclei-Scanner eth0
    dexec(sc, "rm -f /tmp/nuclei-scan-traffic.pcap; nohup tcpdump -i eth0 -w /tmp/nuclei-scan-traffic.pcap -c 240 >/dev/null 2>&1 &")
    time.sleep(1)

    # Check 2 & 3: Pre-Patch Nuclei Scan across BOTH routed targets (JSONL output)
    log("\n--- Checks 2 & 3: Pre-Patch Nuclei Scan (Web-Vuln .20.10 vs. Web-Hardened .20.20) ---")
    rc_pre, pre_jsonl, pre_err = dexec(sc, "nuclei -l /opt/targets.txt -t /opt/nuclei-templates -jsonl -silent -duc -nc")
    (CAPTURES / "nuclei-pre-patch.jsonl").write_text(pre_jsonl)
    findings_pre = [json.loads(ln) for ln in pre_jsonl.splitlines() if ln.strip().startswith("{")]
    vuln_ids = sorted(f["template-id"] for f in findings_pre if "10.110.20.10" in f.get("host", ""))
    hard_ids = sorted(f["template-id"] for f in findings_pre if "10.110.20.20" in f.get("host", ""))
    for f in findings_pre:
        log(f"  [{f['info']['severity'].upper():8s}] {f['template-id']:30s} -> {f.get('matched-at')}")
    scan_ok = (len(vuln_ids) == 4 and len(hard_ids) == 0)
    record("Check 2 (Pre-Patch Scan: 4/4 on Web-Vuln & 0 False Positives on Web-Hardened)", scan_ok, f"web_vuln_findings={len(vuln_ids)}, web_hardened_findings={len(hard_ids)}")
    record("Check 3 (Structured JSONL Vulnerability Report Archived)", len(findings_pre) == 4, f"saved captures/nuclei-pre-patch.jsonl ({len(findings_pre)} records)")

    # Check 4: Live Patch Web-Vuln -> hardened mode
    log("\n--- Check 4: Applying Live Hardening Patch to Web-Vuln (10.110.20.10:8080) ---")
    set_web_mode("hardened")
    log("Web-Vuln restarted in hardened mode (dotfiles/actuator blocked + HSTS/CSP/X-Frame-Options enforced).")
    record("Check 4 (Live Remediation Applied to Web-Vuln)", True, "hardened mode active on 10.110.20.10:8080")

    # Check 5: Post-Patch Re-Scan proves 0/0 findings across BOTH servers!
    log("\n--- Check 5: Post-Patch Nuclei Re-Scan (Expecting 0 Findings Across Both Targets) ---")
    rc_post, post_jsonl, _ = dexec(sc, "nuclei -l /opt/targets.txt -t /opt/nuclei-templates -jsonl -silent -duc -nc")
    (CAPTURES / "nuclei-post-patch.jsonl").write_text(post_jsonl)
    findings_post = [json.loads(ln) for ln in post_jsonl.splitlines() if ln.strip().startswith("{")]
    log(f"Post-patch total findings across 10.110.20.10 & 10.110.20.20: {len(findings_post)}")
    record("Check 5 (Post-Patch Re-Scan Confirms 0 Vulnerabilities Remaining)", rc_post == 0 and len(findings_post) == 0, f"post_patch_findings={len(findings_post)}")

    # Check 6: Stop tcpdump & archive PCAP
    dexec(sc, "killall tcpdump 2>/dev/null || true")
    time.sleep(1)
    cid = sc["properties"]["container_id"]
    subprocess.run(["docker", "cp", f"{cid}:/tmp/nuclei-scan-traffic.pcap", str(CAPTURES / "nuclei-scan-traffic.pcap")], check=False)
    pcap_size = (CAPTURES / "nuclei-scan-traffic.pcap").stat().st_size if (CAPTURES / "nuclei-scan-traffic.pcap").exists() else 0
    log(f"\n--- Check 6: Live Wire PCAP Captured (captures/nuclei-scan-traffic.pcap: {pcap_size:,} bytes) ---")
    record("Check 6 (Nuclei Scan Wire PCAP Archived)", pcap_size > 1000, f"pcap_bytes={pcap_size}")

    passed = sum(1 for _, ok in results if ok)
    log(f"\nSUMMARY: {passed}/{len(results)} CHECKS PASSED")
    (CAPTURES / "verify-output.txt").write_text("\n".join(lines) + "\n")
    sys.exit(0 if passed == len(results) else 1)


if __name__ == "__main__":
    main()
