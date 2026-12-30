#!/usr/bin/env python3
"""End-to-end 6-check verification of Yelp/detect-secrets 1.5.0 Forced Push Gate."""
import json, os, re, subprocess, time, urllib.request
from pathlib import Path

GNS3 = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-detect-secrets-egress-push-gate"
ROOT = Path(__file__).resolve().parent.parent
CAP = ROOT / "captures"

FAKE_AWS_KEY = "AKIA" + "IOSFODNN7EXAMPLE"
FAKE_RSA_HDR = "-----BEGIN RSA " + "PRIVATE KEY-----"

def api(method, path):
    with urllib.request.urlopen(urllib.request.Request(f"{GNS3}/v2{path}", method=method), timeout=60) as r:
        return json.loads(r.read())

def dexec(cid, cmd, check=True):
    return subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], check=check, capture_output=True, text=True)

def push_file(cid, url, filename, content):
    py = (
        "import json, urllib.request, urllib.error\n"
        f"req = urllib.request.Request({url!r}, data=json.dumps({{'filename': {filename!r}, 'content': {content!r}}}).encode(), headers={{'Content-Type': 'application/json'}})\n"
        "try:\n"
        "    r = urllib.request.urlopen(req, timeout=8)\n"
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

    # Start packet-buffered WAN wire capture on Prod-Git-Registry eth0
    dexec(nodes["Prod-Git-Registry"], "killall tcpdump 2>/dev/null || true; rm -f /tmp/detect-secrets-gate.pcap; nohup tcpdump -U -i eth0 -s 0 -nn -w /tmp/detect-secrets-gate.pcap 'tcp port 8080' >/tmp/tcpdump.log 2>&1 &", check=False)
    time.sleep(1.5)

    # T1: Direct bypass from Dev-Workstation to Prod-Git-Registry blocked by Edge-FRR-FW
    bypass = dexec(nodes["Dev-Workstation"], "curl -sS --max-time 2 -X POST http://198.51.100.20:8080/v1/commits -d '{\"filename\":\"x\"}'", check=False)
    fw_out = dexec(nodes["Edge-FRR-FW"], "$(command -v iptables-nft || command -v iptables) -L FORWARD -v -n").stdout
    drop_pkts = sum(int(m.group(1)) for m in re.finditer(r"^\s*(\d+)\s+\d+\s+DROP\s+.*198\.51\.100\.0/24", fw_out, re.M))
    ok1 = (bypass.returncode != 0 and drop_pkts >= 2)
    record("T1_FW_BLOCKS_DIRECT_GIT_BYPASS", ok1, f"bypass_rc={bypass.returncode}, fw_drop_pkts={drop_pkts}")

    # T2: Clean FRR BGP config accepted (HTTP 200)
    clean_cfg = "hostname edge-r1\nrouter bgp 65101\n neighbor 10.94.12.2 remote-as 65102\n"
    c2, b2 = push_file(nodes["Dev-Workstation"], "http://172.16.94.10:8080/v1/push", "bgp.conf", clean_cfg)
    ok2 = (c2 == 200 and b2["decision"] == "ACCEPTED")
    record("T2_CLEAN_NETOPS_CONFIG_ACCEPTED_200", ok2, f"http={c2}, decision={b2['decision']}, filename={b2.get('filename')}")

    # T3: Config leaking AWS Access Key blocked 403 by Yelp/detect-secrets
    aws_leak = f"export AWS_ACCESS_KEY_ID={FAKE_AWS_KEY}\nexport REGION=us-west-2\n"
    c3, b3 = push_file(nodes["Dev-Workstation"], "http://172.16.94.10:8080/v1/push", "deploy.env", aws_leak)
    (CAP / "blocked-aws-key.json").write_text(json.dumps(b3, indent=2) + "\n")
    ok3 = (c3 == 403 and b3.get("reason") == "SECRET_DETECTED" and "AWS Access Key" in b3.get("secret_types", []))
    record("T3_DETECT_SECRETS_BLOCKS_AWS_KEY_403", ok3, f"http={c3}, secret_types={b3.get('secret_types')}")

    # T4: Config leaking RSA Private Key header blocked 403 by Yelp/detect-secrets
    rsa_leak = f"{FAKE_RSA_HDR}\nMIIEowIBAAKCAQEAtestdummyline\n"
    c4, b4 = push_file(nodes["Dev-Workstation"], "http://172.16.94.10:8080/v1/push", "tls.key", rsa_leak)
    (CAP / "blocked-private-key.json").write_text(json.dumps(b4, indent=2) + "\n")
    ok4 = (c4 == 403 and b4.get("reason") == "SECRET_DETECTED" and "Private Key" in b4.get("secret_types", []))
    record("T4_DETECT_SECRETS_BLOCKS_PRIVATE_KEY_403", ok4, f"http={c4}, secret_types={b4.get('secret_types')}")

    # T5: Audit stats & Prod-Git-Registry ledger prove 1 clean commit stored & 0 secrets leaked
    stats = json.loads(dexec(nodes["Dev-Workstation"], "curl -fsS http://172.16.94.10:8080/v1/stats").stdout)
    commits = json.loads(dexec(nodes["Prod-Git-Registry"], "python3 -c \"import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8080/v1/commits').read().decode())\"").stdout)
    (CAP / "secretgate-stats.json").write_text(json.dumps(stats, indent=2) + "\n")
    (CAP / "prod-git-commits.json").write_text(json.dumps(commits, indent=2) + "\n")
    blob = json.dumps(commits)
    leaked_cnt = sum(1 for s in (FAKE_AWS_KEY, FAKE_RSA_HDR) if s in blob)
    ok5 = (stats["accepted"] == 1 and stats["blocked"] == 2 and commits["count"] == 1 and leaked_cnt == 0)
    record("T5_STATS_AND_REGISTRY_ZERO_SECRET_LEAK", ok5, f"stats={stats}, stored_commits={commits['count']}, leaked_secrets={leaked_cnt}")

    # T6: Export WAN wire PCAP & verify 0 direct Dev packets and 0 raw secret bytes on WAN wire!
    dexec(nodes["Prod-Git-Registry"], "killall -INT tcpdump 2>/dev/null || true; sleep 1", check=False)
    pcap_local = CAP / "detect-secrets-gate.pcap"
    subprocess.run(["docker", "cp", f"{nodes['Prod-Git-Registry']}:/tmp/detect-secrets-gate.pcap", str(pcap_local)], check=True)
    raw_pcap = pcap_local.read_bytes()
    dump = dexec(nodes["Prod-Git-Registry"], "tcpdump -nn -r /tmp/detect-secrets-gate.pcap 2>/dev/null").stdout
    gate_pkts = sum(1 for ln in dump.splitlines() if "172.16.94.10" in ln)
    dev_pkts = sum(1 for ln in dump.splitlines() if "10.94.10." in ln)
    wire_secret_hits = sum(1 for s in (FAKE_AWS_KEY, FAKE_RSA_HDR) if s.encode() in raw_pcap)
    ok6 = (len(raw_pcap) > 500 and gate_pkts >= 10 and dev_pkts == 0 and wire_secret_hits == 0)
    record("T6_WIRE_PCAP_CLEAN_PUSH_ONLY_ZERO_SECRETS", ok6, f"pcap_bytes={len(raw_pcap)}, gate_pkts={gate_pkts}, dev_wire_pkts={dev_pkts}, wire_secret_hits={wire_secret_hits}")

    passed = sum(1 for _, ok, _ in results if ok)
    lines = [
        "=== Yelp/detect-secrets 1.5.0 Forced Push Gate Verification ===",
        *[f"[{'PASS' if ok else 'FAIL'}] {n}: {d}" for n, ok, d in results],
        f"SUMMARY: {passed}/{len(results)} PASS",
    ]
    (CAP / "verify-output.txt").write_text("\n".join(lines) + "\n")
    print(f"SUMMARY: {passed}/{len(results)} PASS")
    if passed != len(results):
        raise SystemExit(1)

if __name__ == "__main__":
    main()
