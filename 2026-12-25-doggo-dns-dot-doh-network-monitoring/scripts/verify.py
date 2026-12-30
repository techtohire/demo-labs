#!/usr/bin/env python3
"""End-to-end 6-check verification of mr-karan/doggo v1.5.0 Multi-Protocol DNS & DoH Lab."""
import json, os, re, subprocess, time, urllib.request
from pathlib import Path

GNS3 = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-doggo-dns-dot-doh-network-monitoring"
ROOT = Path(__file__).resolve().parent.parent
CAP = ROOT / "captures"

def api(method, path):
    with urllib.request.urlopen(urllib.request.Request(f"{GNS3}/v2{path}", method=method), timeout=60) as r:
        return json.loads(r.read())

def dexec(cid, cmd, check=True):
    return subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], check=check, capture_output=True, text=True)

def doggo_json(cid, args_str):
    out = dexec(cid, f"doggo --json {args_str}").stdout
    return json.loads(out[out.find("{"):])

def first_answer(data):
    for resp in data.get("responses") or []:
        for ans in resp.get("answers") or []:
            if ans.get("address"):
                return ans["address"]
    return None

def first_status(data):
    for resp in data.get("responses", []):
        for q in resp.get("queries", []):
            if q.get("status"):
                return q["status"]
        for ans in resp.get("answers", []):
            if ans.get("status"):
                return ans["status"]
    return json.dumps(data)

def main():
    CAP.mkdir(parents=True, exist_ok=True)
    proj = next(p for p in api("GET", "/projects") if p["name"] == PROJECT_NAME)
    nodes = {n["name"]: n["properties"]["container_id"] for n in api("GET", f"/projects/{proj['project_id']}/nodes") if "container_id" in n.get("properties", {})}

    results = []
    def record(name, ok, detail):
        results.append((name, ok, detail))
        print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")

    # Start packet-buffered wire capture on Core-DNS-Server eth0
    dexec(nodes["Core-DNS-Server"], "killall tcpdump 2>/dev/null || true; rm -f /tmp/doggo-dns-doh.pcap; nohup tcpdump -U -i eth0 -nn -w /tmp/doggo-dns-doh.pcap 'port 53 or port 8443' >/tmp/tcpdump.log 2>&1 &", check=False)
    time.sleep(1.5)

    # T1: Edge-FRR-FW drops WAN-Spoofer DNS UDP/53 & DoH TCP/8443 probes
    w_dns = dexec(nodes["WAN-Spoofer"], "dig +time=1 +tries=1 @172.16.97.10 app.corp.lab A", check=False)
    w_doh = dexec(nodes["WAN-Spoofer"], "curl -skS --max-time 2 https://172.16.97.10:8443/dns-query", check=False)
    fw_out = dexec(nodes["Edge-FRR-FW"], "$(command -v iptables-nft || command -v iptables) -L FORWARD -v -n").stdout
    drop_pkts = sum(int(m.group(1)) for m in re.finditer(r"^\s*(\d+)\s+\d+\s+DROP\s+.*192\.0\.2\.0/24", fw_out, re.M))
    ok1 = (w_dns.returncode != 0 and w_doh.returncode != 0 and drop_pkts >= 2)
    record("T1_FW_DROPS_WAN_DNS_AND_DOH_PROBES", ok1, f"wan_dns_rc={w_dns.returncode}, wan_doh_rc={w_doh.returncode}, fw_drop_pkts={drop_pkts}")

    # T2: doggo UDP/53 A + TCP/53 A + UDP/53 TXT DMARC baseline
    j_udp = doggo_json(nodes["NetMon-Doggo-Probe"], "app.corp.lab A @udp://172.16.97.10:53")
    j_tcp = doggo_json(nodes["NetMon-Doggo-Probe"], "bgp.core.lab A @tcp://172.16.97.10:53")
    j_txt = doggo_json(nodes["NetMon-Doggo-Probe"], "_dmarc.corp.lab TXT @udp://172.16.97.10:53")
    (CAP / "doggo-baseline.json").write_text(json.dumps({"udp": j_udp, "tcp": j_tcp, "txt": j_txt}, indent=2) + "\n")
    a_udp = first_answer(j_udp)
    a_tcp = first_answer(j_tcp)
    a_txt = first_answer(j_txt) or ""
    ok2 = (a_udp == "172.16.97.50" and a_tcp == "10.255.97.1" and "DMARC1" in a_txt)
    record("T2_DOGGO_UDP_AND_TCP_A_AND_TXT_BASELINE", ok2, f"udp_a={a_udp}, tcp_a={a_tcp}, dmarc_ok={'DMARC1' in a_txt}")

    # T3: doggo RFC 8484 DNS-over-HTTPS (DoH) encrypted query
    j_doh = doggo_json(nodes["NetMon-Doggo-Probe"], "--skip-hostname-verification app.corp.lab A @https://172.16.97.10:8443/dns-query")
    (CAP / "doggo-doh.json").write_text(json.dumps(j_doh, indent=2) + "\n")
    a_doh = first_answer(j_doh)
    ok3 = (a_doh == "172.16.97.50")
    record("T3_DOGGO_DOH_ENCRYPTED_DNS_QUERY", ok3, f"doh_a={a_doh}")

    # T4: NXDOMAIN detection (0 answers) + Live DNS drift injection caught immediately!
    j_nx = doggo_json(nodes["NetMon-Doggo-Probe"], "rogue-c2.corp.lab A @udp://172.16.97.10:53")
    nx_ok = (first_answer(j_nx) is None and j_nx.get("responses", [{}])[0].get("answers") is None)
    drift_recs = {
        "app.corp.lab": {"A": "198.51.100.99"},
        "bgp.core.lab": {"A": "10.255.97.1"},
        "_dmarc.corp.lab": {"TXT": "v=DMARC1; p=reject; rua=mailto:secops@corp.lab"},
    }
    dexec(nodes["Core-DNS-Server"], f"printf '%s' {json.dumps(json.dumps(drift_recs))} > /etc/dns-records.json")
    j_drift = doggo_json(nodes["NetMon-Doggo-Probe"], "--skip-hostname-verification app.corp.lab A @https://172.16.97.10:8443/dns-query")
    (CAP / "doggo-drift-detected.json").write_text(json.dumps(j_drift, indent=2) + "\n")
    a_drift = first_answer(j_drift)
    ok4 = (nx_ok and a_drift == "198.51.100.99")
    record("T4_DOGGO_DETECTS_NXDOMAIN_AND_LIVE_RECORD_DRIFT", ok4, f"nxdomain_empty_ans={nx_ok}, drifted_ip={a_drift}, expected=172.16.97.50")

    # T5: Remediate DNS drift back to 172.16.97.50 & verify HEALTHY
    clean_recs = dict(drift_recs, **{"app.corp.lab": {"A": "172.16.97.50"}})
    dexec(nodes["Core-DNS-Server"], f"printf '%s' {json.dumps(json.dumps(clean_recs))} > /etc/dns-records.json")
    j_rec = doggo_json(nodes["NetMon-Doggo-Probe"], "app.corp.lab A @udp://172.16.97.10:53")
    a_rec = first_answer(j_rec)
    ok5 = (a_rec == "172.16.97.50")
    record("T5_REMEDIATION_RESTORES_EXPECTED_RECORD", ok5, f"recovered_a={a_rec}")

    # T6: Export live wire PCAP & verify UDP/53 + TCP/53 + DoH/8443 traffic & 0 WAN packets!
    time.sleep(1.5)
    dexec(nodes["Core-DNS-Server"], "killall -INT tcpdump 2>/dev/null || true; sleep 1", check=False)
    pcap_local = CAP / "doggo-dns-doh.pcap"
    subprocess.run(["docker", "cp", f"{nodes['Core-DNS-Server']}:/tmp/doggo-dns-doh.pcap", str(pcap_local)], check=True)
    dump = dexec(nodes["Core-DNS-Server"], "tcpdump -nn -r /tmp/doggo-dns-doh.pcap 2>/dev/null").stdout
    udp53 = sum(1 for ln in dump.splitlines() if (".53:" in ln or ".53 >" in ln) and "Flags" not in ln)
    tcp53 = sum(1 for ln in dump.splitlines() if (".53:" in ln or ".53 >" in ln) and "Flags" in ln)
    doh8443 = sum(1 for ln in dump.splitlines() if ".8443" in ln)
    wan_pkts = sum(1 for ln in dump.splitlines() if "192.0.2." in ln)
    pcap_bytes = pcap_local.stat().st_size
    ok6 = (pcap_bytes > 1500 and udp53 >= 6 and tcp53 >= 6 and doh8443 >= 10 and wan_pkts == 0)
    record("T6_WIRE_PCAP_UDP_TCP_DOH_ZERO_WAN", ok6, f"pcap_bytes={pcap_bytes}, udp53={udp53}, tcp53={tcp53}, doh8443={doh8443}, wan_wire_pkts={wan_pkts}")

    passed = sum(1 for _, ok, _ in results if ok)
    lines = [
        "=== mr-karan/doggo v1.5.0 Multi-Protocol DNS & DoH Monitoring Verification ===",
        *[f"[{'PASS' if ok else 'FAIL'}] {n}: {d}" for n, ok, d in results],
        f"SUMMARY: {passed}/{len(results)} PASS",
    ]
    (CAP / "verify-output.txt").write_text("\n".join(lines) + "\n")
    print(f"SUMMARY: {passed}/{len(results)} PASS")
    if passed != len(results):
        raise SystemExit(1)

if __name__ == "__main__":
    main()
