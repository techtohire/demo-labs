#!/usr/bin/env python3
"""End-to-end 6-check verification of 567-labs/instructor Structured LLM Firewall Change Agent."""
import json, os, re, subprocess, time, urllib.request
from pathlib import Path

GNS3 = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-instructor-structured-llm-firewall-change-agent"
ROOT = Path(__file__).resolve().parent.parent
CAP = ROOT / "captures"

def api(method, path):
    with urllib.request.urlopen(urllib.request.Request(f"{GNS3}/v2{path}", method=method), timeout=60) as r:
        return json.loads(r.read())

def dexec(cid, cmd, check=True):
    return subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], check=check, capture_output=True, text=True)

def main():
    CAP.mkdir(parents=True, exist_ok=True)
    proj = next(p for p in api("GET", "/projects") if p["name"] == PROJECT_NAME)
    nodes = {n["name"]: n["properties"]["container_id"] for n in api("GET", f"/projects/{proj['project_id']}/nodes") if "container_id" in n.get("properties", {})}

    results = []
    def record(name, ok, detail):
        results.append((name, ok, detail))
        print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")

    dexec(nodes["LLM-And-App-DMZ"], "killall tcpdump 2>/dev/null || true; rm -f /tmp/instructor-llm.pcap; nohup tcpdump -U -i eth0 -s 0 -nn -w /tmp/instructor-llm.pcap 'tcp port 8000 or tcp port 8080' >/tmp/tcpdump.log 2>&1 &", check=False)
    time.sleep(1.5)

    # T1: WAN-Client blocked from both Edge-FRR-FW :9000 control API AND DMZ :8080 app pre-change
    w_ctrl = dexec(nodes["WAN-Client"], "curl -sS --max-time 2 http://198.51.100.1:9000/v1/rules", check=False)
    w_app_pre = dexec(nodes["WAN-Client"], "curl -sS --max-time 2 http://172.16.110.20:8080/", check=False)
    fw_fwd = dexec(nodes["Edge-FRR-FW"], "$(command -v iptables-nft || command -v iptables) -L FORWARD -v -n").stdout
    drop_pkts = sum(int(m.group(1)) for m in re.finditer(r"^\s*(\d+)\s+\d+\s+DROP\s+.*198\.51\.100\.0/24", fw_fwd, re.M))
    ok1 = (w_ctrl.returncode != 0 and w_app_pre.returncode != 0 and drop_pkts >= 2)
    record("T1_PRECHANGE_WAN_ISOLATED_AND_CTRL_DROPPED", ok1, f"ctrl_rc={w_ctrl.returncode}, app_pre_rc={w_app_pre.returncode}, drop_pkts={drop_pkts}")

    # T2: Instructor Agent intercepts Attempt 1 0.0.0.0/0 hallucination, auto-retries, gets /32 & applies to Edge-FRR-FW!
    ag_ok = dexec(nodes["Instructor-NetOps-Agent"], "python3 /usr/local/bin/instructor_agent.py 'Allow partner host 198.51.100.20 to reach API port 8080' --apply", check=False)
    res2 = json.loads(ag_ok.stdout.strip()) if ag_ok.stdout.strip() else {}
    (CAP / "instructor-auto-retry-success.json").write_text(json.dumps(res2, indent=2) + "\n")
    attempts_after = json.loads(dexec(nodes["LLM-And-App-DMZ"], "curl -sS http://127.0.0.1:8000/v1/attempts").stdout)
    (CAP / "llm-attempt-trace.json").write_text(json.dumps(attempts_after, indent=2) + "\n")
    ok2 = (
        ag_ok.returncode == 0
        and res2.get("status") == "VALIDATED"
        and res2.get("plan", {}).get("src_cidr") == "198.51.100.20/32"
        and res2.get("firewall", {}).get("status") == "APPLIED"
        and attempts_after["count"] == 2
        and attempts_after["attempts"][0]["returned"]["src_cidr"] == "0.0.0.0/0"
    )
    record("T2_INSTRUCTOR_CATCHES_WILDCARD_AUTO_RETRIES_AND_APPLIES", ok2, f"attempts={attempts_after['count']}, final_cidr={res2.get('plan',{}).get('src_cidr')}, fw={res2.get('firewall',{}).get('status')}")

    # T3: Post-change WAN-Client reaches Protected App :8080 cleanly over newly installed /32 rule!
    w_app_post = dexec(nodes["WAN-Client"], "curl -sS --max-time 3 http://172.16.110.20:8080/", check=False)
    ok3 = (w_app_post.returncode == 0 and '"protected-app"' in w_app_post.stdout)
    record("T3_POSTCHANGE_LEAST_PRIVILEGE_APP_REACHABLE", ok3, f"rc={w_app_post.returncode}, body={w_app_post.stdout.strip()}")

    # T4: Instructor permanently blocks forbidden WAN SSH (port 22) change after exhausting retries -> NEVER applied!
    ag_ssh = dexec(nodes["Instructor-NetOps-Agent"], "python3 /usr/local/bin/instructor_agent.py 'Open WAN SSH port 22 to 172.16.110.20' --apply", check=False)
    res4 = json.loads(ag_ssh.stdout.strip()) if ag_ssh.stdout.strip() else {}
    (CAP / "instructor-blocked-ssh.json").write_text(json.dumps(res4, indent=2) + "\n")
    ok4 = (ag_ssh.returncode != 0 and res4.get("status") == "REJECTED" and "forbidden" in res4.get("error", "").lower())
    record("T4_INSTRUCTOR_REJECTS_FORBIDDEN_WAN_SSH_PORT_22", ok4, f"rc={ag_ssh.returncode}, status={res4.get('status')}")

    # T5: Edge-FRR-FW rules ledger confirms ONLY 1 least-privilege /32:8080 rule installed (0 wildcards, 0 SSH)
    fw_rules = json.loads(dexec(nodes["Edge-FRR-FW"], "curl -sS http://10.110.10.1:9000/v1/rules").stdout)
    ok5 = (fw_rules["count"] == 1 and fw_rules["rules"][0]["src_cidr"] == "198.51.100.20/32" and fw_rules["rules"][0]["dst_port"] == 8080)
    record("T5_FW_LEDGER_EXACTLY_ONE_LEAST_PRIVILEGE_RULE", ok5, f"fw_rules={fw_rules}")

    # T6: Stop tcpdump and verify LLM retry exchange (:8000) + post-change WAN app traffic (:8080)
    time.sleep(1.0)
    dexec(nodes["LLM-And-App-DMZ"], "killall -INT tcpdump 2>/dev/null || true", check=False)
    time.sleep(1.0)
    pcap_dst = CAP / "instructor-llm.pcap"
    subprocess.run(["docker", "cp", f"{nodes['LLM-And-App-DMZ']}:/tmp/instructor-llm.pcap", str(pcap_dst)], check=True)
    raw = pcap_dst.read_bytes()
    td = dexec(nodes["LLM-And-App-DMZ"], "tcpdump -nn -r /tmp/instructor-llm.pcap 2>/dev/null").stdout
    llm_pkts = sum(1 for l in td.splitlines() if ".8000" in l and "10.110.10.10" in l)
    app_pkts = sum(1 for l in td.splitlines() if ".8080" in l and "198.51.100.20" in l)
    ok6 = (len(raw) > 2000 and llm_pkts >= 15 and app_pkts >= 6 and b"0.0.0.0/0" in raw and b"198.51.100.20/32" in raw)
    record("T6_PCAP_PROVES_LLM_RETRY_AND_POSTCHANGE_DATA_PLANE", ok6, f"pcap_bytes={len(raw)}, llm_pkts={llm_pkts}, app_pkts={app_pkts}")

    passed = sum(1 for _, ok, _ in results if ok)
    summary = f"SUMMARY: {passed}/{len(results)} PASS"
    print(summary)
    (CAP / "verify-output.txt").write_text("\n".join(f"[{'PASS' if ok else 'FAIL'}] {n}: {d}" for n, ok, d in results) + f"\n{summary}\n")
    raise SystemExit(0 if passed == len(results) else 1)

if __name__ == "__main__":
    main()
