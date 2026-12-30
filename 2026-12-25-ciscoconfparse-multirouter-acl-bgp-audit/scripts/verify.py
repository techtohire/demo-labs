#!/usr/bin/env python3
import os, sys, json, time, subprocess, urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-ciscoconfparse-multirouter-acl-bgp-audit"
BASE_DIR = Path(__file__).resolve().parent.parent
CAP_DIR = BASE_DIR / "captures"
CAP_DIR.mkdir(exist_ok=True)

def api(method, path):
    with urllib.request.urlopen(f"{GNS3_SERVER}/v2{path}", timeout=30) as r:
        return json.loads(r.read())

def run_in(cid, cmd):
    return subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)

def main():
    projs = api("GET", "/projects")
    pid = next(p["project_id"] for p in projs if p["name"] == PROJECT_NAME)
    nodes = api("GET", f"/projects/{pid}/nodes")
    cids = {n["name"]: n["properties"]["container_id"] for n in nodes if n.get("properties", {}).get("container_id")}

    results = []
    def record(name, ok, detail):
        tag = "PASS" if ok else "FAIL"
        line = f"[{tag}] {name}: {detail}"
        print(line)
        results.append((ok, line))

    run_in(cids["CCP-Auditor"], "pkill -9 tcpdump 2>/dev/null || true; rm -f /tmp/ccp-ssh.pcap")
    subprocess.run(["docker", "exec", "-d", cids["CCP-Auditor"], "tcpdump", "-U", "--immediate-mode", "-i", "eth0", "-s", "0", "-w", "/tmp/ccp-ssh.pcap", "tcp", "port", "22"], check=True)
    time.sleep(1)

    r1 = run_in(cids["R1-Edge"], "ping -c 2 -W 2 -I 10.255.130.1 10.255.130.3")
    record("T1_EBGP_FABRIC_R1_TO_R3_LOOPBACK_REACHABLE", r1.returncode == 0, f"ping_rc={r1.returncode}")

    r2 = run_in(cids["CCP-Auditor"], "python3 /usr/local/bin/ciscoconfparse-auditor.py")
    j2 = json.loads(r2.stdout)
    (CAP_DIR / "ccp-baseline-pass.json").write_text(json.dumps(j2, indent=2) + "\n")
    record("T2_BASELINE_CISCOCONFPARSE_AUDIT_3OF3_COMPLIANT", r2.returncode == 0 and j2["compliant"] is True, f"rc={r2.returncode}, routers={len(j2['routers'])}")

    run_in(cids["R3-Branch"], "vtysh -c 'conf t' -c 'router bgp 65433' -c 'neighbor 198.51.100.99 remote-as 65999' -c 'address-family ipv4 unicast' -c 'no neighbor 10.130.23.1 prefix-list PERMIT-CORP-NETS out'")
    r3 = run_in(cids["CCP-Auditor"], "python3 /usr/local/bin/ciscoconfparse-auditor.py")
    j3 = json.loads(r3.stdout)
    (CAP_DIR / "ccp-drift-fail.json").write_text(json.dumps(j3, indent=2) + "\n")
    r3_v = next(x["violations"] for x in j3["routers"] if x["router"] == "R3-Branch")
    t3_ok = r3.returncode == 2 and any("65999" in v for v in r3_v) and any("missing_out_prefix_list" in v for v in r3_v)
    record("T3_CISCOCONFPARSE_CATCHES_ROGUE_ASN_AND_MISSING_PREFIX_LIST", t3_ok, f"rc={r3.returncode}, r3_violations={r3_v}")

    run_in(cids["R3-Branch"], "vtysh -c 'conf t' -c 'router bgp 65433' -c 'no neighbor 198.51.100.99 remote-as 65999' -c 'address-family ipv4 unicast' -c 'neighbor 10.130.23.1 prefix-list PERMIT-CORP-NETS out'")
    r4 = run_in(cids["CCP-Auditor"], "python3 /usr/local/bin/ciscoconfparse-auditor.py")
    j4 = json.loads(r4.stdout)
    (CAP_DIR / "ccp-remediated-pass.json").write_text(json.dumps(j4, indent=2) + "\n")
    record("T4_REMEDIATION_RESTORES_100PCT_COMPLIANCE", r4.returncode == 0 and j4["compliant"] is True, f"rc={r4.returncode}, compliant={j4['compliant']}")

    asns = [x["local_asn"] for x in j4["routers"]]
    record("T5_STRUCTURED_BGP_HIERARCHY_EXTRACTED_EXACT", asns == ["65431", "65432", "65433"], f"asns={asns}")

    time.sleep(1)
    run_in(cids["CCP-Auditor"], "pkill -INT tcpdump || true")
    time.sleep(1)
    pcap_local = CAP_DIR / "ciscoconfparse-ssh-audit.pcap"
    subprocess.run(["docker", "cp", f"{cids['CCP-Auditor']}:/tmp/ccp-ssh.pcap", str(pcap_local)], check=True)
    pcap_bytes = pcap_local.stat().st_size if pcap_local.exists() else 0
    tcp_sum = run_in(cids["CCP-Auditor"], "tcpdump -nn -r /tmp/ccp-ssh.pcap 2>/dev/null || true").stdout
    p1 = sum(1 for ln in tcp_sum.splitlines() if "10.130.99.11" in ln)
    p2 = sum(1 for ln in tcp_sum.splitlines() if "10.130.99.12" in ln)
    p3 = sum(1 for ln in tcp_sum.splitlines() if "10.130.99.13" in ln)
    record("T6_SSH_PCAP_PROVES_3_ROUTER_AUDIT_POLLING", pcap_bytes > 20000 and p1 >= 20 and p2 >= 20 and p3 >= 20, f"pcap_bytes={pcap_bytes}, r1={p1}, r2={p2}, r3={p3}")

    passed = sum(1 for ok, _ in results if ok)
    summary = f"SUMMARY: {passed}/{len(results)} PASS"
    print(summary)
    (CAP_DIR / "verify-output.txt").write_text("\n".join(line for _, line in results) + "\n" + summary + "\n")
    sys.exit(0 if passed == len(results) else 1)

if __name__ == "__main__":
    main()
