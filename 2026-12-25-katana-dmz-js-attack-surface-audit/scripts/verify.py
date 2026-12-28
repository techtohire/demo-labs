#!/usr/bin/env python3
"""Automated 6-check verification for Katana v1.9.0 DMZ JS/API Attack-Surface Crawling & Hardening Lab."""
import json
import os
import pathlib
import subprocess
import sys
import time
import urllib.parse
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-katana-dmz-js-attack-surface-audit"
BASE_DIR = pathlib.Path(__file__).resolve().parent.parent
CAP_DIR = BASE_DIR / "captures"
CAP_DIR.mkdir(parents=True, exist_ok=True)

SENSITIVE_PATHS = [
    "/api/v1/internal/users",
    "/api/v1/internal/config",
    "/graphql/playground",
    "/admin/debug-console",
    "/swagger/openapi.json",
]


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
    dmz_link = None
    for lk in links:
        ids = {x["node_id"] for x in lk["nodes"]}
        if nids["Edge-FRR"] in ids and nids["DMZ-Portal"] in ids:
            dmz_link = lk["link_id"]
            break
    return pid, cids, dmz_link


def dexec(cid, cmd):
    return subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)


def dstart(cid, cmd):
    subprocess.run(["docker", "exec", "-d", cid, "sh", "-c", cmd], check=True)


def parse_katana_paths(jsonl_text):
    paths = set()
    for line in jsonl_text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
            ep = obj.get("request", {}).get("endpoint", "")
            if ep:
                paths.add(urllib.parse.urlparse(ep).path)
        except Exception:
            pass
    return sorted(paths)


def main():
    pid, cids, dmz_link = get_lab()
    recon, dmz = cids["Recon-Katana"], cids["DMZ-Portal"]
    results = []

    def record(num, name, ok, detail):
        status = "PASS" if ok else "FAIL"
        results.append((num, name, ok, detail))
        print(f"[CHECK {num}/6] {status} — {name}")
        print(f"    {detail}")

    # CHECK 1: Katana v1.9.0 installed, routed DMZ reachable & OOB-NAT DOWN
    ver = dexec(recon, "/usr/local/bin/katana -version 2>&1").stdout.strip().replace("\n", " ")
    oob_state = dexec(recon, "cat /sys/class/net/eth1/operstate").stdout.strip()
    health = dexec(recon, "curl -fsS http://172.16.27.10:8080/health").stdout.strip()
    c1_ok = ("1.9." in ver) and (oob_state == "down") and ('"ok"' in health)
    record(1, "Katana v1.9.0 ready, routed DMZ reachable & air-gapped OOB-NAT", c1_ok,
           f"ver={ver[:60]} | OOB-eth1={oob_state} | health={health}")

    # Start GNS3 native wire capture on Edge-FRR:eth1 <-> DMZ-Portal:eth0
    try:
        api("POST", f"/projects/{pid}/links/{dmz_link}/stop_capture")
    except Exception:
        pass
    api("POST", f"/projects/{pid}/links/{dmz_link}/start_capture",
        {"capture_file_name": "katana-dmz-crawl.pcap", "data_link_type": "DLT_EN10MB"})
    time.sleep(1)

    # CHECK 2: Phase 1 Crawl — Katana discovers ALL 5 hidden JS, robots.txt & sitemap endpoints!
    r_before = dexec(
        recon,
        "/usr/local/bin/katana -u http://172.16.27.10:8080 -jc -kf all -d 3 -jsonl -silent",
    )
    (CAP_DIR / "katana-before-hardening.jsonl").write_text(r_before.stdout, encoding="utf-8")
    before_paths = parse_katana_paths(r_before.stdout)
    found_leaks = sorted([p for p in SENSITIVE_PATHS if p in before_paths])
    c2_ok = len(found_leaks) == 5
    record(2, "Phase 1 Katana crawl exposes all 5 hidden JS/robots/sitemap routes", c2_ok,
           f"total_urls={len(before_paths)} | leaked_found={len(found_leaks)}/5 {found_leaks}")

    # CHECK 3: Verify vulnerable endpoints return 200 OK before hardening
    vuln_codes = {}
    for sp in SENSITIVE_PATHS:
        code = dexec(recon, f"curl -s -o /dev/null -w '%{{http_code}}' http://172.16.27.10:8080{sp}").stdout.strip()
        vuln_codes[sp] = int(code or "0")
    c3_ok = all(v == 200 for v in vuln_codes.values())
    record(3, "All 5 discovered internal/debug routes confirmed exposed (HTTP 200)", c3_ok,
           f"before_http_codes={vuln_codes}")

    # CHECK 4: Apply DMZ Hardening — strip JS/robots/sitemap leaks & lock internal routes to 403!
    dexec(dmz, "killall python3 2>/dev/null || true")
    dstart(dmz, "PORTAL_MODE=hardened python3 /usr/local/bin/dmz_portal.py >/tmp/dmz_portal.log 2>&1")
    time.sleep(2)
    r_after = dexec(
        recon,
        "/usr/local/bin/katana -u http://172.16.27.10:8080 -jc -kf all -d 3 -jsonl -silent",
    )
    (CAP_DIR / "katana-after-hardening.jsonl").write_text(r_after.stdout, encoding="utf-8")
    after_paths = parse_katana_paths(r_after.stdout)
    after_leaks = sorted([p for p in SENSITIVE_PATHS if p in after_paths])
    c4_ok = (len(after_leaks) == 0) and ("/docs" in after_paths) and ("/health" in after_paths)
    record(4, "Phase 2 post-hardening Katana crawl finds 0/5 leaks (100% reduction!)", c4_ok,
           f"after_total_urls={len(after_paths)} | leaked_remaining={len(after_leaks)}/5 | public_ok={['/docs','/health']}")

    # CHECK 5: Verify direct probes against all 5 former leak paths now return 403 Forbidden while /health=200
    hard_codes = {}
    for sp in SENSITIVE_PATHS:
        code = dexec(recon, f"curl -s -o /dev/null -w '%{{http_code}}' http://172.16.27.10:8080{sp}").stdout.strip()
        hard_codes[sp] = int(code or "0")
    pub_code = int(dexec(recon, "curl -s -o /dev/null -w '%{http_code}' http://172.16.27.10:8080/health").stdout.strip() or "0")
    c5_ok = all(v == 403 for v in hard_codes.values()) and (pub_code == 200)
    record(5, "Direct probes to all 5 sensitive routes blocked (403) & /health=200", c5_ok,
           f"after_http_codes={hard_codes} | /health={pub_code}")

    # CHECK 6: Stop capture & download GNS3 wire PCAP
    time.sleep(1)
    api("POST", f"/projects/{pid}/links/{dmz_link}/stop_capture")
    pcap_path = CAP_DIR / "katana-dmz-crawl.pcap"
    with urllib.request.urlopen(
        f"{GNS3_SERVER}/v2/projects/{pid}/files/project-files/captures/katana-dmz-crawl.pcap",
        timeout=20,
    ) as resp:
        pcap_path.write_bytes(resp.read())
    pcap_size = pcap_path.stat().st_size
    c6_ok = pcap_size > 4096
    record(6, "Wire-level DMZ Katana crawl PCAP & before/after JSONL reports captured", c6_ok,
           f"pcap_bytes={pcap_size} | before_lines={len(r_before.stdout.splitlines())} | after_lines={len(r_after.stdout.splitlines())}")

    passed = sum(1 for _, _, ok, _ in results if ok)
    print(f"\nSUMMARY: {passed}/6 CHECKS PASSED")
    sys.exit(0 if passed == 6 else 1)


if __name__ == "__main__":
    main()
