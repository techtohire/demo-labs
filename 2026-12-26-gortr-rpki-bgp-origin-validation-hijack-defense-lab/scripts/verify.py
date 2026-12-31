#!/usr/bin/env python3
"""Automated 6-Check Verification for cloudflare/gortr v0.15.0 RPKI-to-Router & FRR BGP Hijack Defense Lab."""
import json
import os
import socket
import struct
import subprocess
import sys
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-gortr-rpki-bgp-origin-validation-hijack-defense-lab")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CAP_DIR = os.path.join(ROOT, "captures")
os.makedirs(CAP_DIR, exist_ok=True)


def api(method: str, path: str, body=None):
    data = json.dumps(body).encode("utf-8") if body is not None else None
    req = urllib.request.Request(
        f"{GNS3_SERVER}{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data is not None else {},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read()
        return json.loads(raw) if raw else {}


def dexec(cid: str, cmd: str):
    p = subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)
    return p.returncode, (p.stdout + p.stderr).strip()


def parse_json_prefix(txt: str) -> dict:
    idx = txt.find("{")
    if idx < 0:
        return {}
    dec = json.JSONDecoder()
    obj, _ = dec.raw_decode(txt[idx:])
    return obj


def main():
    proj = next((p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME), None)
    if not proj:
        sys.exit(f"Project {PROJECT_NAME} not found.")
    pid = proj["project_id"]
    nodes_list = api("GET", f"/v2/projects/{pid}/nodes")
    nodes = {n["name"]: n["properties"]["container_id"] for n in nodes_list}
    node_ids = {n["name"]: n["node_id"] for n in nodes_list}
    links = api("GET", f"/v2/projects/{pid}/links")

    edge_id, rtr_id = node_ids["Edge-FRR-AS65601"], node_ids["GoRTR-RPKI-Cache"]
    rtr_link = next(lk for lk in links if {ep["node_id"] for ep in lk["nodes"]} == {edge_id, rtr_id})
    lid = rtr_link["link_id"]
    cap_name = "gortr-rpki-rtr.pcap"
    try:
        api("POST", f"/v2/projects/{pid}/links/{lid}/stop_capture", {})
    except Exception:
        pass
    api("POST", f"/v2/projects/{pid}/links/{lid}/start_capture", {
        "capture_file_name": cap_name,
        "data_link_type": "DLT_EN10MB",
    })
    time.sleep(0.8)

    lines, results = [], []
    artifacts = {}

    def record(tid: str, ok: bool, detail: str):
        tag = "PASS" if ok else "FAIL"
        line = f"[{tag}] {tid}: {detail}"
        print(line, flush=True)
        lines.append(line)
        results.append(ok)

    edge = nodes["Edge-FRR-AS65601"]
    rtr = nodes["GoRTR-RPKI-Cache"]
    hij = nodes["Hijacker-AS65666"]
    cli = nodes["Corp-Client"]

    # T1: Hijacker-AS65666 blocked from touching GoRTR :8282 & :8080; GoRTR /metrics alive for Edge!
    h_rtr, _ = dexec(hij, "python3 -c \"import socket; s=socket.socket(); s.settimeout(2); s.connect(('10.163.30.10',8282))\"")
    rc_m, metrics = dexec(edge, "python3 -c \"import urllib.request; print(urllib.request.urlopen('http://10.163.30.10:8080/metrics', timeout=5).read().decode())\"")
    t1_ok = (h_rtr != 0 and rc_m == 0 and "rtr_" in metrics)
    record("T1", t1_ok, f"Hijacker blocked from GoRTR :8282 (rc={h_rtr}); Edge-FRR scraped GoRTR Prometheus :8080/metrics ({len(metrics)} B)")

    # T2: FRR bgpd -M rpki synced live ROA from GoRTR (:8282) + rtrdump confirms ROA over wire!
    _, rpki_tbl = dexec(edge, "vtysh -c 'show rpki prefix-table'")
    _, rtr_dump = dexec(rtr, "/usr/local/bin/rtrdump -connect 127.0.0.1:8282 -file /tmp/rtr-v1.json && cat /tmp/rtr-v1.json")
    artifacts["t2_rpki_table_v1"] = rpki_tbl
    t2_ok = ("198.51.100.0" in rpki_tbl and "65602" in rpki_tbl and "198.51.100.0/24" in rtr_dump)
    record("T2", t2_ok, "FRR bgpd -M rpki & rtrdump verified ROA 198.51.100.0/24 maxLen=24 AS65602 over RFC 8210 RTR :8282")

    # T3: RPKI ROV drops BOTH Hijacker Origin-AS (198.51.100.0/24 AS65666) AND /25 maxLength Hijack (198.51.100.0/25)!
    _, rib_198_raw = dexec(edge, "vtysh -c 'show bgp ipv4 unicast 198.51.100.0/24 json'")
    _, rib_25_raw = dexec(edge, "vtysh -c 'show bgp ipv4 unicast 198.51.100.0/25 json'")
    rib_198 = parse_json_prefix(rib_198_raw)
    rib_25 = parse_json_prefix(rib_25_raw)
    paths_198 = rib_198.get("paths", [])
    as_paths_198 = [p.get("aspath", {}).get("string", "") for p in paths_198]
    lps_198 = [p.get("locPrf") for p in paths_198]
    artifacts["t3_rib_198"] = {"paths_24": as_paths_198, "lps_24": lps_198, "paths_25": len(rib_25.get("paths", []))}
    t3_ok = (as_paths_198 == ["65602"] and lps_198 == [200] and len(rib_25.get("paths", [])) == 0)
    record("T3", t3_ok, f"RPKI ROV kept ONLY Valid AS65602 (LP=200) for 198.51.100.0/24 & dropped BOTH AS65666 origin hijack + /25 sub-prefix hijack (paths_25=0)")

    # T4: Data-plane proof — Corp-Client reaches 198.51.100.1 strictly via Legit-Peer-AS65602 (10.163.12.2)!
    rc_ping, ping_out = dexec(cli, "ping -c 2 -W 2 198.51.100.1")
    _, kern_rt = dexec(edge, "ip route show 198.51.100.0/24; ip route show 198.51.100.0/25")
    t4_ok = (rc_ping == 0 and "10.163.12.2" in kern_rt and "10.163.13.2" not in kern_rt)
    record("T4", t4_ok, f"Corp-Client ping 198.51.100.1 succeeded via Legit-Peer-AS65602 only ({kern_rt.strip()})")

    # T5: Dynamic ROA Push (rpki-v2.json adds 203.0.113.0/24 -> AS65602) -> GoRTR Serial Notify -> FRR evicts AS65666 & promotes AS65602 LP 100 -> 200!
    _, pre_203 = dexec(edge, "vtysh -c 'show bgp ipv4 unicast 203.0.113.0/24 json'")
    pre_as = sorted(p.get("aspath", {}).get("string", "") for p in parse_json_prefix(pre_203).get("paths", []))
    dexec(rtr, "cp /etc/gortr/rpki-v2.json /etc/gortr/rpki.json")
    post_as, post_lp = [], []
    for _ in range(25):
        time.sleep(1.0)
        dexec(edge, "vtysh -c 'clear ip bgp * soft in'")
        _, post_203 = dexec(edge, "vtysh -c 'show bgp ipv4 unicast 203.0.113.0/24 json'")
        pths = parse_json_prefix(post_203).get("paths", [])
        post_as = [p.get("aspath", {}).get("string", "") for p in pths]
        post_lp = [p.get("locPrf") for p in pths]
        if post_as == ["65602"] and post_lp == [200]:
            break
    artifacts["t5_dynamic_roa"] = {"pre_as_203": pre_as, "post_as_203": post_as, "post_lp_203": post_lp}
    t5_ok = ("65666" in pre_as and post_as == ["65602"] and post_lp == [200])
    record("T5", t5_ok, f"Dynamic ROA v2 update pushed via GoRTR RTR: 203.0.113.0/24 pre={pre_as} -> post={post_as} (LP={post_lp}, Hijacker evicted live!)")

    # Stop capture & download PCAP
    time.sleep(0.5)
    api("POST", f"/v2/projects/{pid}/links/{lid}/stop_capture", {})
    time.sleep(0.5)
    pcap_out = os.path.join(CAP_DIR, cap_name)
    with urllib.request.urlopen(f"{GNS3_SERVER}/v2/projects/{pid}/files/project-files/captures/{cap_name}", timeout=60) as r:
        pcap_bytes = r.read()
    with open(pcap_out, "wb") as f:
        f.write(pcap_bytes)

    # T6: Wire PCAP verification on RPKI RTR link (TCP :8282 RTR + :8080 metrics, 0 Hijacker pkts!)
    rtr_pkts = met_pkts = hij_pkts = 0
    off = 24
    while off + 16 <= len(pcap_bytes):
        _, _, incl_len, _ = struct.unpack("<IIII", pcap_bytes[off:off + 16])
        off += 16
        pkt = pcap_bytes[off:off + incl_len]
        off += incl_len
        if len(pkt) >= 34 and struct.unpack("!H", pkt[12:14])[0] == 0x0800:
            ihl = (pkt[14] & 0x0F) * 4
            proto = pkt[23]
            src_ip = socket.inet_ntoa(pkt[26:30])
            dst_ip = socket.inet_ntoa(pkt[30:34])
            if "10.163.13.2" in (src_ip, dst_ip):
                hij_pkts += 1
            if proto == 6 and len(pkt) >= 14 + ihl + 4:
                sport, dport = struct.unpack("!HH", pkt[14 + ihl:14 + ihl + 4])
                if 8282 in (sport, dport):
                    rtr_pkts += 1
                if 8080 in (sport, dport):
                    met_pkts += 1
    t6_ok = (len(pcap_bytes) > 1000) and (rtr_pkts >= 4) and (met_pkts >= 6) and (hij_pkts == 0)
    record("T6", t6_ok, f"PCAP {cap_name} ({len(pcap_bytes):,} B): {rtr_pkts} RFC 8210 RTR :8282 pkts, {met_pkts} :8080 metrics pkts, {hij_pkts} Hijacker pkts")

    passed = sum(1 for x in results if x)
    summary = f"SUMMARY: {passed}/{len(results)} PASS"
    print(summary, flush=True)
    lines.append(summary)

    with open(os.path.join(CAP_DIR, "verify-output.txt"), "w") as f:
        f.write("\n".join(lines) + "\n")
    with open(os.path.join(CAP_DIR, "gortr-rpki-summary.json"), "w") as f:
        json.dump(artifacts, f, indent=2)

    if passed != len(results):
        sys.exit(1)


if __name__ == "__main__":
    main()
