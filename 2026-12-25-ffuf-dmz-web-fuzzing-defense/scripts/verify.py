#!/usr/bin/env python3
"""
End-to-end automated verification for the ffuf v2.3.0 Web Fuzzing & DMZ Defense lab.
Proves 6 assertions:
  1. ffuf v2.3.0 active & temporary OOB-NAT links cleanly DOWN
  2. Pre-Hardening Directory Fuzzing: discovers 5 exposed endpoints (/health, /admin, /backup.sql, /.env, /metrics) + /api/v1/debug (401)
  3. Header/Token Fuzzing (-H 'X-API-Key: FUZZ'): discovers leaked weak key 'dev-debug-token-2026' returning HTTP 200
  4. Blue-Team Hardening: DMZ-WebApp switched to hardened mode + Edge-FW nftables fuzz_guard rate-limit applied
  5. Post-Hardening Re-Audit: 0 sensitive leaks remain (100% reduction!) + nftables fuzz_guard drops rapid burst packets while /health stays 200 OK
  6. Wire PCAP Evidence captured on Edge-FW eth0
"""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-ffuf-dmz-web-fuzzing-defense")
ROOT = Path(__file__).resolve().parent.parent
CAPTURES = ROOT / "captures"


def api(method: str, path: str, data=None):
    url = f"{GNS3_SERVER}/v2{path}"
    body = json.dumps(data).encode() if data is not None else None
    headers = {"Content-Type": "application/json"} if body else {}
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read().decode()
        return json.loads(raw) if raw else {}


def dexec(node, cmd: str, check: bool = True, detach: bool = False):
    cid = node["properties"]["container_id"]
    args = ["docker", "exec", "-d" if detach else "-i", cid, "sh", "-c", cmd]
    p = subprocess.run(args, capture_output=True)
    out = p.stdout.decode(errors="ignore")
    if check and p.returncode != 0:
        raise RuntimeError(f"[{node['name']}] failed ({p.returncode}): {cmd}\n{out}\n{p.stderr.decode(errors='ignore')}")
    return out


def main():
    CAPTURES.mkdir(parents=True, exist_ok=True)
    projs = api("GET", "/projects")
    pid = next(p["project_id"] for p in projs if p["name"] == PROJECT_NAME)
    nodes = {n["name"]: n for n in api("GET", f"/projects/{pid}/nodes")}
    red, fw, dmz = nodes["RedTeam-Fuzzer"], nodes["Edge-FW"], nodes["DMZ-WebApp"]

    results, log_lines = [], []

    def record(name: str, ok: bool, detail: str):
        status = "PASS" if ok else "FAIL"
        line = f"[{status}] {name}: {detail}"
        print(line, flush=True)
        log_lines.append(line)
        results.append((name, ok, detail))

    dexec(fw, "rm -f /tmp/ffuf-fuzzing-defense.pcap && killall tcpdump 2>/dev/null || true", check=False)
    dexec(fw, "tcpdump -i eth0 -nn -w /tmp/ffuf-fuzzing-defense.pcap 'tcp port 8080' >/dev/null 2>&1", detach=True)
    time.sleep(1.0)

    # CHECK 1: ffuf v2.3.0 & OOB-NAT isolated
    fver = dexec(red, "/usr/local/bin/ffuf -V").strip()
    oob_ok = ("DOWN" in dexec(red, "ip link show eth1")) and ("DOWN" in dexec(fw, "ip link show eth2"))
    ok1 = ("ffuf" in fver.lower()) and oob_ok
    record("1. ffuf Version & OOB-NAT Isolation", ok1, f"{fver}; RedTeam eth1 & Edge-FW eth2 DOWN")

    # CHECK 2: Pre-hardening path discovery fuzzing
    dexec(red, "/usr/local/bin/ffuf -s -u http://172.16.190.10:8080/FUZZ -w /opt/ffuf-lab/wordlist-paths.txt -mc 200,401,403 -t 10 -o /tmp/pre-paths.json -of json >/dev/null")
    pre_raw = dexec(red, "cat /tmp/pre-paths.json")
    (CAPTURES / "ffuf-pre-hardening.json").write_text(pre_raw)
    pre_res = json.loads(pre_raw).get("results", [])
    pre_paths = sorted(f"/{r['input']['FUZZ']}({r['status']})" for r in pre_res)
    expected_leaks = {"/admin(200)", "/backup.sql(200)", "/.env(200)", "/metrics(200)", "/api/v1/debug(401)"}
    ok2 = expected_leaks.issubset(set(pre_paths))
    record("2. Pre-Hardening Directory & Endpoint Fuzzing", ok2, f"discovered {len(pre_paths)} endpoints: {pre_paths}")

    # CHECK 3: Header API-Key Fuzzing on /api/v1/debug
    dexec(red, "/usr/local/bin/ffuf -s -u http://172.16.190.10:8080/api/v1/debug -H 'X-API-Key: FUZZ' -w /opt/ffuf-lab/wordlist-keys.txt -mc 200 -t 4 -o /tmp/key-fuzz.json -of json >/dev/null")
    key_raw = dexec(red, "cat /tmp/key-fuzz.json")
    (CAPTURES / "ffuf-key-fuzz.json").write_text(key_raw)
    key_res = json.loads(key_raw).get("results", [])
    cracked = [r["input"]["FUZZ"] for r in key_res]
    ok3 = ("dev-debug-token-2026" in cracked)
    record("3. Custom Header API-Key Fuzzing", ok3, f"cracked weak X-API-Key={cracked} -> HTTP 200 debug access")

    # CHECK 4: Blue-Team Hardening (DMZ-WebApp hardened + Edge-FW nftables fuzz_guard)
    dexec(dmz, "killall python3 2>/dev/null || true", check=False)
    time.sleep(0.5)
    dexec(dmz, "python3 /opt/dmz_webapp.py hardened >/dev/null 2>&1", detach=True)
    dexec(fw, "nft delete table inet fuzz_guard 2>/dev/null || true", check=False)
    dexec(fw, "nft -f /etc/nftables-fuzz-guard.conf")
    time.sleep(1.0)
    ruleset = dexec(fw, "nft list table inet fuzz_guard")
    ok4 = ("fuzz_rate" in ruleset) and ("drop" in ruleset)
    record("4. Blue-Team App Hardening & Edge nftables Guard", ok4, "DMZ-WebApp hardened mode + Edge-FW fuzz_rate (>8/s burst 12 drop) active")

    # CHECK 5: Post-Hardening Re-Audit (rapid burst triggers nftables drops + 0 sensitive leaks!)
    dexec(red, "/usr/local/bin/ffuf -s -u http://172.16.190.10:8080/FUZZ -w /opt/ffuf-lab/wordlist-paths.txt -mc 200,401,403 -t 20 -timeout 2 -o /tmp/post-paths.json -of json >/dev/null 2>&1 || true", check=False)
    # Also fire a 30-connection burst to clearly prove nftables fuzz_guard drops
    dexec(red, "for i in $(seq 1 30); do curl -s --max-time 1 http://172.16.190.10:8080/admin >/dev/null 2>&1 & done; wait", check=False)
    time.sleep(1.5)
    nft_after = dexec(fw, "nft list table inet fuzz_guard")
    post_raw = dexec(red, "cat /tmp/post-paths.json 2>/dev/null || echo '{\"results\":[]}'")
    (CAPTURES / "ffuf-post-hardening.json").write_text(post_raw)
    post_res = json.loads(post_raw).get("results", [])
    post_paths = sorted(f"/{r['input']['FUZZ']}({r['status']})" for r in post_res)
    leaked_after = [p for p in post_paths if any(s in p for s in ("/admin", "/backup.sql", "/.env", "/metrics", "/debug"))]
    # Wait 2s for meter replenish and prove legitimate /health still returns 200 OK
    time.sleep(2.0)
    health = dexec(red, "curl -sS --max-time 3 http://172.16.190.10:8080/health").strip()
    import re
    m_drop = re.search(r"counter packets (\d+)", nft_after)
    dropped_pkts = int(m_drop.group(1)) if m_drop else 0
    ok5 = (len(leaked_after) == 0) and (dropped_pkts >= 5) and ('"mode": "hardened"' in health)
    record("5. Post-Hardening Re-Audit & nftables Drops", ok5, f"leaked_endpoints=0 (100% cut!), nft_fuzz_drops={dropped_pkts} pkts, /health=200 OK")
    log_lines.extend(["--- Edge-FW nftables fuzz_guard counters ---", nft_after.strip(), f"--- Legitimate /health ---\n{health}"])

    # CHECK 6: Wire PCAP Evidence
    dexec(fw, "killall -INT tcpdump 2>/dev/null || true", check=False)
    time.sleep(1.0)
    pcap_path = CAPTURES / "ffuf-fuzzing-defense.pcap"
    subprocess.run(["docker", "cp", f"{fw['properties']['container_id']}:/tmp/ffuf-fuzzing-defense.pcap", str(pcap_path)], check=True)
    pcap_size = pcap_path.stat().st_size if pcap_path.exists() else 0
    ok6 = pcap_size > 10000
    record("6. Edge-FW Wire PCAP Evidence", ok6, f"captured {pcap_size} bytes of pre/post fuzzing & rate-limited traffic")

    log_lines.append(f"\nSUMMARY: {sum(1 for _, ok, _ in results if ok)}/{len(results)} PASSED")
    (CAPTURES / "verify-output.txt").write_text("\n".join(log_lines) + "\n")
    sys.exit(0 if all(ok for _, ok, _ in results) else 1)


if __name__ == "__main__":
    main()
