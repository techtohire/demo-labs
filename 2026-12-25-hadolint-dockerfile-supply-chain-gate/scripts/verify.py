#!/usr/bin/env python3
"""End-to-end 6-check verification of hadolint v2.17.0 Forced Dockerfile Supply-Chain Gate."""
import json, os, re, subprocess, time, urllib.request
from pathlib import Path

GNS3 = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-hadolint-dockerfile-supply-chain-gate"
ROOT = Path(__file__).resolve().parent.parent
CAP = ROOT / "captures"

SAFE_DF = """FROM alpine:3.20
RUN apk add --no-cache curl=8.12.1-r0
USER 1000
CMD ["curl", "--version"]
"""
LATEST_SUDO_DF = """FROM ubuntu:latest
RUN sudo apt-get update
"""
PIPE_APT_DF = """FROM debian:12
RUN apt-get update && apt-get install -y curl
RUN curl -s https://example.com/install.sh | sh
"""

def api(method, path):
    with urllib.request.urlopen(urllib.request.Request(f"{GNS3}/v2{path}", method=method), timeout=60) as r:
        return json.loads(r.read())

def dexec(cid, cmd, check=True):
    return subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], check=check, capture_output=True, text=True)

def submit_df(cid, url, name, dockerfile):
    py = (
        "import json, urllib.request, urllib.error\n"
        f"req = urllib.request.Request({url!r}, data=json.dumps({{'name': {name!r}, 'dockerfile': {dockerfile!r}}}).encode(), headers={{'Content-Type': 'application/json'}})\n"
        "try:\n"
        "    r = urllib.request.urlopen(req, timeout=10)\n"
        "    print(r.status)\n"
        "    print(r.read().decode())\n"
        "except urllib.error.HTTPError as e:\n"
        "    print(e.code)\n"
        "    print(e.read().decode())\n"
    )
    out = subprocess.run(["docker", "exec", cid, "python3", "-c", py], check=True, capture_output=True, text=True).stdout.strip().splitlines()
    return int(out[0]), json.loads("\n".join(out[1:]))

def main():
    CAP.mkdir(parents=True, exist_ok=True)
    proj = next(p for p in api("GET", "/projects") if p["name"] == PROJECT_NAME)
    nodes = {n["name"]: n["properties"]["container_id"] for n in api("GET", f"/projects/{proj['project_id']}/nodes") if "container_id" in n.get("properties", {})}

    results = []
    def record(name, ok, detail):
        results.append((name, ok, detail))
        print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")

    # Start packet-buffered WAN wire capture on Prod-Build-Registry eth0
    dexec(nodes["Prod-Build-Registry"], "killall tcpdump 2>/dev/null || true; rm -f /tmp/hadolint-gate.pcap; nohup tcpdump -U -i eth0 -s 0 -nn -w /tmp/hadolint-gate.pcap 'tcp port 8080' >/tmp/tcpdump.log 2>&1 &", check=False)
    time.sleep(1.5)

    # T1: Edge-FRR-FW blocks direct registry bypass from Dev-Builder
    bypass = dexec(nodes["Dev-Builder"], "curl -sS --max-time 2 -X POST http://198.51.100.20:8080/v1/build -d '{\"name\":\"bypass\"}'", check=False)
    fw_out = dexec(nodes["Edge-FRR-FW"], "$(command -v iptables-nft || command -v iptables) -L FORWARD -v -n").stdout
    drop_pkts = sum(int(m.group(1)) for m in re.finditer(r"^\s*(\d+)\s+\d+\s+DROP\s+.*198\.51\.100\.0/24", fw_out, re.M))
    ok1 = (bypass.returncode != 0 and drop_pkts >= 2)
    record("T1_FW_BLOCKS_DIRECT_REGISTRY_BYPASS", ok1, f"bypass_rc={bypass.returncode}, fw_drop_pkts={drop_pkts}")

    # T2: Clean hardened Alpine Dockerfile approved (HTTP 200)
    c2, b2 = submit_df(nodes["Dev-Builder"], "http://172.16.99.10:8080/v1/submit", "Dockerfile.hardened", SAFE_DF)
    ok2 = (c2 == 200 and b2["decision"] == "APPROVED")
    record("T2_HARDENED_DOCKERFILE_APPROVED_200", ok2, f"http={c2}, decision={b2['decision']}, name={b2.get('name')}")

    # T3: Unpinned :latest + sudo Dockerfile blocked 403 (DL3007 + DL3004)
    c3, b3 = submit_df(nodes["Dev-Builder"], "http://172.16.99.10:8080/v1/submit", "Dockerfile.latest", LATEST_SUDO_DF)
    (CAP / "hadolint-blocked-dl3007.json").write_text(json.dumps(b3, indent=2) + "\n")
    ok3 = (c3 == 403 and b3.get("reason") == "DOCKERFILE_POLICY_BLOCKED" and "DL3007" in b3.get("codes", []) and "DL3004" in b3.get("codes", []))
    record("T3_HADOLINT_BLOCKS_LATEST_AND_SUDO_403", ok3, f"http={c3}, codes={b3.get('codes')}")

    # T4: Unpinned apt-get + piped shell without pipefail blocked 403 (DL3008 + DL4006)
    c4, b4 = submit_df(nodes["Dev-Builder"], "http://172.16.99.10:8080/v1/submit", "Dockerfile.pipe", PIPE_APT_DF)
    (CAP / "hadolint-blocked-dl4006.json").write_text(json.dumps(b4, indent=2) + "\n")
    ok4 = (c4 == 403 and b4.get("reason") == "DOCKERFILE_POLICY_BLOCKED" and "DL3008" in b4.get("codes", []) and "DL4006" in b4.get("codes", []))
    record("T4_HADOLINT_BLOCKS_APT_AND_PIPEFAIL_403", ok4, f"http={c4}, codes={b4.get('codes')}")

    # T5: Audit stats & Prod-Build-Registry ledger prove ONLY 1 hardened build queued & 0 insecure Dockerfiles
    stats = json.loads(dexec(nodes["Dev-Builder"], "curl -fsS http://172.16.99.10:8080/v1/stats").stdout)
    builds = json.loads(dexec(nodes["Prod-Build-Registry"], "python3 -c \"import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8080/v1/approved').read().decode())\"").stdout)
    (CAP / "hadolint-stats.json").write_text(json.dumps(stats, indent=2) + "\n")
    (CAP / "prod-approved-builds.json").write_text(json.dumps(builds, indent=2) + "\n")
    blob = json.dumps(builds)
    bad_hits = sum(1 for tok in ("ubuntu:latest", "sudo ", "| sh") if tok in blob)
    ok5 = (stats["approved"] == 1 and stats["blocked"] == 2 and builds["count"] == 1 and bad_hits == 0)
    record("T5_STATS_AND_REGISTRY_ZERO_INSECURE_BUILDS", ok5, f"stats={stats}, queued_builds={builds['count']}, insecure_hits={bad_hits}")

    # T6: Export WAN wire PCAP & verify 0 direct dev packets and 0 insecure payloads on wire
    time.sleep(1.0)
    dexec(nodes["Prod-Build-Registry"], "killall -INT tcpdump 2>/dev/null || true; sleep 1", check=False)
    pcap_local = CAP / "hadolint-gate.pcap"
    subprocess.run(["docker", "cp", f"{nodes['Prod-Build-Registry']}:/tmp/hadolint-gate.pcap", str(pcap_local)], check=True)
    raw_pcap = pcap_local.read_bytes()
    dump = dexec(nodes["Prod-Build-Registry"], "tcpdump -nn -r /tmp/hadolint-gate.pcap 2>/dev/null").stdout
    gate_pkts = sum(1 for ln in dump.splitlines() if "172.16.99.10" in ln)
    dev_pkts = sum(1 for ln in dump.splitlines() if "10.99.10." in ln)
    wire_bad = sum(1 for tok in (b"ubuntu:latest", b"sudo ", b"| sh") if tok in raw_pcap)
    ok6 = (len(raw_pcap) > 500 and gate_pkts >= 10 and dev_pkts == 0 and wire_bad == 0)
    record("T6_WIRE_PCAP_HARDENED_ONLY_ZERO_INSECURE", ok6, f"pcap_bytes={len(raw_pcap)}, gate_pkts={gate_pkts}, dev_wire_pkts={dev_pkts}, wire_insecure_hits={wire_bad}")

    passed = sum(1 for _, ok, _ in results if ok)
    lines = [
        "=== hadolint v2.17.0 Forced Dockerfile Supply-Chain Gate Verification ===",
        *[f"[{'PASS' if ok else 'FAIL'}] {n}: {d}" for n, ok, d in results],
        f"SUMMARY: {passed}/{len(results)} PASS",
    ]
    (CAP / "verify-output.txt").write_text("\n".join(lines) + "\n")
    print(f"SUMMARY: {passed}/{len(results)} PASS")
    if passed != len(results):
        raise SystemExit(1)

if __name__ == "__main__":
    main()
