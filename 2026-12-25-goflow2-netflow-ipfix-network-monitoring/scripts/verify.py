#!/usr/bin/env python3
"""scripts/verify.py — End-to-End 6/6 Verification for netsampler/goflow2 v2.2.7 NetFlow v9 Monitoring Lab."""
import json
import os
import re
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-goflow2-netflow-ipfix-network-monitoring")
DEMO_DIR = Path(__file__).resolve().parent.parent
CAP_DIR = DEMO_DIR / "captures"
CAP_DIR.mkdir(parents=True, exist_ok=True)


def api(method: str, path: str):
    req = urllib.request.Request(f"{GNS3_SERVER}{path}", method=method)
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read()
        return json.loads(raw) if raw else {}


def dexec(cid: str, cmd: str) -> tuple[int, str]:
    res = subprocess.run(["docker", "exec", cid, "sh", "-lc", cmd], capture_output=True, text=True)
    return res.returncode, (res.stdout + res.stderr).strip()


def main():
    projs = [p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise RuntimeError(f"Project {PROJECT_NAME} not found.")
    pid = projs[0]["project_id"]
    nodes = {n["name"]: n["properties"]["container_id"] for n in api("GET", f"/v2/projects/{pid}/nodes") if n.get("node_type") == "docker"}

    exp = nodes["NetFlow-Router-Exporter"]
    fw = nodes["Edge-FRR-FW"]
    col = nodes["GoFlow2-Collector"]
    wan = nodes["WAN-Spoofer"]

    results = []
    lines = ["=== netsampler/goflow2 v2.2.7 NetFlow v9 Network Monitoring Verification ==="]

    def record(name: str, ok: bool, detail: str):
        results.append((name, ok, detail))
        tag = "PASS" if ok else "FAIL"
        msg = f"[{tag}] {name}: {detail}"
        lines.append(msg)
        print(msg)

    dexec(fw, "rm -f /tmp/goflow2-netmon.pcap && nohup tcpdump -i eth1 -s 0 -w /tmp/goflow2-netmon.pcap 'udp port 2055 or tcp port 8080 or host 10.88.30.10' >/dev/null 2>&1 </dev/null &")
    time.sleep(0.8)

    # T1: Edge-FRR-FW drops WAN-Spoofer forged NetFlow UDP/2055 & metrics TCP/8080 probes
    dexec(wan, "python3 /usr/local/bin/send_netflow_v9.py spoof")
    rc_wan_8080, _ = dexec(wan, "nc -z -w 2 172.16.88.10 8080")
    _, fw_drops = dexec(fw, "(iptables-nft -nvL FORWARD 2>/dev/null || iptables -nvL FORWARD) | grep DROP")
    drop_pkts = sum(int(m.group(1)) for m in re.finditer(r"^\s*(\d+)\s+\d+\s+DROP", fw_drops, re.M))
    t1_ok = (rc_wan_8080 != 0) and (drop_pkts >= 2)
    record("T1_FW_DROPS_WAN_SPOOFED_NETFLOW_AND_METRICS", t1_ok, f"wan_8080_rc={rc_wan_8080}, fw_drop_pkts={drop_pkts}")

    # T2: NetFlow-Router-Exporter ships authentic RFC 3954 NetFlow v9 template + 4 multi-protocol flows
    _, send_raw = dexec(exp, "python3 /usr/local/bin/send_netflow_v9.py legit")
    sent = json.loads(send_raw)
    time.sleep(1.2)
    t2_ok = sent.get("sent") is True and sent.get("flows") == 4
    record("T2_NETFLOW_V9_TEMPLATE_AND_FLOWS_EXPORTED", t2_ok, f"bytes={sent.get('bytes')}, flows={sent.get('flows')}, obs_id={sent.get('obs_id')}")

    # T3: GoFlow2 decodes exact 4 NetFlow v9 JSONL records (HTTPS 443, DNS 53, BGP 179, SSH 22) with ASN enrichment!
    _, jsonl_raw = dexec(col, "cat /var/log/goflow2-flows.jsonl 2>/dev/null || true")
    (CAP_DIR / "goflow2-flows.jsonl").write_text(jsonl_raw + "\n")
    recs = [json.loads(l) for l in jsonl_raw.splitlines() if l.strip()]
    ports = sorted({r.get("dst_port") for r in recs})
    samplers = sorted({r.get("sampler_address") for r in recs})
    asns = sorted({(r.get("src_as"), r.get("dst_as")) for r in recs})
    t3_ok = (len(recs) == 4) and (ports == [22, 53, 179, 443]) and (samplers == ["10.88.10.10"]) and ((65101, 65200) in asns)
    record("T3_GOFLOW2_DECODED_NETFLOW_V9_JSONL", t3_ok, f"records={len(recs)}, dst_ports={ports}, sampler={samplers}, asns={asns}")

    # T4: GoFlow2 HTTP /templates & /metrics expose live NetFlow v9 template & Prometheus counters
    _, tmpl_raw = dexec(exp, "curl -sS http://172.16.88.10:8080/templates")
    _, prom_raw = dexec(exp, "curl -sS http://172.16.88.10:8080/metrics")
    (CAP_DIR / "goflow2-templates.json").write_text(tmpl_raw + "\n")
    (CAP_DIR / "goflow2-metrics.prom").write_text("\n".join(l for l in prom_raw.splitlines() if "flow_" in l or "goflow" in l) + "\n")
    has_nf_metric = ("flow_process_nf" in prom_raw) or ("goflow2_" in prom_raw) or ("flow_decoder" in prom_raw)
    has_tmpl = ("256" in tmpl_raw) and ("10.88.10.10" in tmpl_raw)
    t4_ok = has_tmpl and has_nf_metric
    record("T4_GOFLOW2_TEMPLATES_AND_PROMETHEUS_METRICS", t4_ok, f"template_256_loaded={has_tmpl}, prom_metrics_ok={has_nf_metric}")

    # T5: Zero spoofed WAN flows (obs_id 999 / 203.0.113.250 / AS 65999) in decoded flow archive
    spoof_seen = any(r.get("observation_domain_id") == 999 or r.get("src_as") == 65999 or r.get("src_addr") == "203.0.113.250" for r in recs)
    t5_ok = not spoof_seen
    record("T5_ZERO_SPOOFED_WAN_FLOWS_ACCEPTED", t5_ok, f"spoofed_flow_seen={spoof_seen}, total_valid_records={len(recs)}")

    # T6: Wire PCAP proof on Edge-FRR-FW eth1 (NetFlow UDP/2055 + Metrics TCP/8080, 0 WAN packets)
    time.sleep(0.5)
    dexec(fw, "killall tcpdump 2>/dev/null || true")
    time.sleep(0.5)
    pcap_path = CAP_DIR / "goflow2-netmon.pcap"
    subprocess.run(["docker", "cp", f"{fw}:/tmp/goflow2-netmon.pcap", str(pcap_path)], check=True)
    _, nf_pkts_s = dexec(fw, "tcpdump -nn -r /tmp/goflow2-netmon.pcap 'udp port 2055' 2>/dev/null | wc -l")
    _, http_pkts_s = dexec(fw, "tcpdump -nn -r /tmp/goflow2-netmon.pcap 'tcp port 8080' 2>/dev/null | wc -l")
    _, wan_pkts_s = dexec(fw, "tcpdump -nn -r /tmp/goflow2-netmon.pcap 'host 10.88.30.10' 2>/dev/null | wc -l")
    nf_pkts = int(nf_pkts_s.strip() or "0")
    http_pkts = int(http_pkts_s.strip() or "0")
    wan_pkts = int(wan_pkts_s.strip() or "0")
    raw_pcap = pcap_path.read_bytes()
    t6_ok = (len(raw_pcap) > 1000) and (nf_pkts >= 1) and (http_pkts >= 10) and (wan_pkts == 0)
    record("T6_WIRE_PCAP_NETFLOW_AND_METRICS_ZERO_WAN", t6_ok, f"pcap_bytes={len(raw_pcap)}, udp_2055_pkts={nf_pkts}, tcp_8080_pkts={http_pkts}, wan_wire_pkts={wan_pkts}")

    passed = sum(1 for _, ok, _ in results if ok)
    summary = f"SUMMARY: {passed}/{len(results)} PASS"
    lines.append(summary)
    print(summary)
    (CAP_DIR / "verify-output.txt").write_text("\n".join(lines) + "\n")
    if passed != len(results):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
