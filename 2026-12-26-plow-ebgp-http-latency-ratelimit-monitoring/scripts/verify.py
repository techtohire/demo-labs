#!/usr/bin/env python3
"""End-to-end 6-check verification for Plow Multi-AS FRR eBGP HTTP Latency & Rate-Limit Monitoring."""
import json
import os
import re
import struct
import subprocess
import sys
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-plow-ebgp-http-latency-ratelimit-monitoring")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CAP = os.path.join(ROOT, "captures")
os.makedirs(CAP, exist_ok=True)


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


def dexec(cid: str, cmd: str) -> tuple[int, str]:
    p = subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)
    return p.returncode, (p.stdout + p.stderr).strip()


def dpy(cid: str, code: str) -> tuple[int, str]:
    p = subprocess.run(["docker", "exec", cid, "python3", "-c", code], capture_output=True, text=True)
    return p.returncode, (p.stdout + p.stderr).strip()


def parse_duration_ms(s: str) -> float:
    s = s.strip()
    m = re.match(r"^([0-9.]+)\s*(ns|µs|us|ms|s)$", s)
    if not m:
        return -1.0
    val, unit = float(m.group(1)), m.group(2)
    if unit == "ns":
        return val / 1e6
    if unit in ("µs", "us"):
        return val / 1e3
    if unit == "ms":
        return val
    return val * 1000.0


def run_plow(cid: str, args: str) -> dict:
    rc, out = dexec(cid, f"/usr/local/bin/plow --json -i 0 {args}")
    dec = json.JSONDecoder()
    objs = []
    pos = 0
    while True:
        idx = out.find("{", pos)
        if idx < 0:
            break
        try:
            obj, end = dec.raw_decode(out, idx)
            objs.append(obj)
            pos = end
        except Exception:
            pos = idx + 1
    if not objs:
        raise RuntimeError(f"plow produced no JSON (rc={rc}): {out}")
    return objs[-1]


def parse_pcap_transit(pcap_path: str) -> dict:
    with open(pcap_path, "rb") as f:
        data = f.read()
    pos = 24
    total_pkts = 0
    http_pkts = 0
    bgp_pkts = 0
    wan_pkts = 0
    while pos + 16 <= len(data):
        _, _, incl_len, _ = struct.unpack("<IIII", data[pos : pos + 16])
        pkt = data[pos + 16 : pos + 16 + incl_len]
        pos += 16 + incl_len
        total_pkts += 1
        if len(pkt) >= 34 and struct.unpack("!H", pkt[12:14])[0] == 0x0800:
            ihl = (pkt[14] & 0x0F) * 4
            proto = pkt[23]
            src = ".".join(str(b) for b in pkt[26:30])
            dst = ".".join(str(b) for b in pkt[30:34])
            if src.startswith("198.51.100.") or dst.startswith("198.51.100."):
                wan_pkts += 1
            if proto == 6 and len(pkt) >= 14 + ihl + 4:
                sport, dport = struct.unpack("!HH", pkt[14 + ihl : 14 + ihl + 4])
                if {src, dst} == {"10.142.10.10", "10.142.20.10"} and (sport == 8080 or dport == 8080):
                    http_pkts += 1
                if sport == 179 or dport == 179:
                    bgp_pkts += 1
    return {"pcap_bytes": len(data), "total_pkts": total_pkts, "http_pkts": http_pkts, "bgp_pkts": bgp_pkts, "wan_pkts": wan_pkts}


def main():
    projects = api("GET", "/v2/projects")
    proj = next((p for p in projects if p["name"] == PROJECT_NAME), None)
    if not proj:
        sys.exit(f"Project {PROJECT_NAME} not found.")
    pid = proj["project_id"]
    nodes_list = api("GET", f"/v2/projects/{pid}/nodes")
    nid = {n["name"]: n["node_id"] for n in nodes_list}
    cid = {n["name"]: n["properties"]["container_id"] for n in nodes_list}

    # Capture live on eBGP transit link Edge-FRR-AS65421 <-> Core-FRR-AS65422
    links = api("GET", f"/v2/projects/{pid}/links")
    transit_link = next(
        lk for lk in links if {ep["node_id"] for ep in lk["nodes"]} == {nid["Edge-FRR-AS65421"], nid["Core-FRR-AS65422"]}
    )
    cap_file = "plow-ebgp-transit.pcap"
    try:
        api("POST", f"/v2/projects/{pid}/links/{transit_link['link_id']}/stop_capture", {})
    except Exception:
        pass
    api(
        "POST",
        f"/v2/projects/{pid}/links/{transit_link['link_id']}/start_capture",
        {"capture_file_name": cap_file, "data_link_type": "DLT_EN10MB"},
    )
    time.sleep(0.8)

    results = []
    def record(name: str, ok: bool, detail: str):
        results.append((name, ok, detail))
        print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")

    # T1: Dual FRR eBGP AS 65421 <-> AS 65422 Established & BGP Routes Propagated
    _, r1_bgp = dexec(cid["Edge-FRR-AS65421"], "vtysh -c 'show ip route bgp'")
    _, r2_bgp = dexec(cid["Core-FRR-AS65422"], "vtysh -c 'show ip route bgp'")
    t1_ok = ("10.142.20.0/24" in r1_bgp and "172.16.142.2" in r1_bgp and "10.142.10.0/24" in r2_bgp and "172.16.142.1" in r2_bgp)
    record("T1_EBGP_AS65421_AS65422_ROUTES_PROPAGATED", t1_ok, f"as65421_learns_20={'10.142.20.0/24' in r1_bgp}, as65422_learns_10={'10.142.10.0/24' in r2_bgp}")

    # T2: WAN-Attacker blocked cold at Edge-FRR-AS65421
    _, wan_out = dpy(
        cid["WAN-Attacker"],
        "import urllib.request\ntry: print(urllib.request.urlopen('http://10.142.20.10:8080/api/v1/health', timeout=2).read().decode())\nexcept Exception: print('BLOCKED')",
    )
    _, fw_out = dexec(cid["Edge-FRR-AS65421"], "iptables-nft -L FORWARD -n -v -x")
    wan_drops = sum(int(l.split()[0]) for l in fw_out.splitlines() if len(l.split()) >= 7 and l.split()[2] == "DROP" and "eth2" in l)
    t2_ok = ("BLOCKED" in wan_out and wan_drops >= 1)
    record("T2_WAN_PERIMETER_DROP_AT_AS65421", t2_ok, f"wan_probe={wan_out}, fw_eth2_drops={wan_drops}")

    # T3: Baseline plow HTTP SLO probe across eBGP (p95 < 25ms, 100% 2xx)
    dexec(cid["Core-FRR-AS65422"], "tc qdisc del dev eth0 root 2>/dev/null || true")
    base = run_plow(cid["Plow-Monitor"], "-c 4 -n 40 http://10.142.20.10:8080/api/v1/health")
    base_2xx = base["Summary"]["Counts"].get("2xx", 0)
    base_p95 = parse_duration_ms(base["Percentiles"]["P95"])
    base_mean = parse_duration_ms(base["Statistics"]["Latency"]["Mean"])
    t3_ok = (base_2xx == 40 and 0 < base_p95 < 25.0)
    record("T3_PLOW_BASELINE_EBGP_SLO_PASS", t3_ok, f"2xx={base_2xx}/40, mean={base_mean:.2f}ms, p95={base_p95:.2f}ms, rps={base['Summary']['RPS']:.1f}")

    # T4: Inject 45ms netem delay on Core-FRR-AS65422 transit -> plow detects SLO breach (p95 >= 40ms), then remove -> recovers!
    dexec(cid["Core-FRR-AS65422"], "tc qdisc replace dev eth0 root netem delay 45ms")
    deg = run_plow(cid["Plow-Monitor"], "-c 4 -n 30 http://10.142.20.10:8080/api/v1/health")
    deg_p95 = parse_duration_ms(deg["Percentiles"]["P95"])
    deg_mean = parse_duration_ms(deg["Statistics"]["Latency"]["Mean"])
    dexec(cid["Core-FRR-AS65422"], "tc qdisc del dev eth0 root 2>/dev/null || true")
    rec = run_plow(cid["Plow-Monitor"], "-c 4 -n 30 http://10.142.20.10:8080/api/v1/health")
    rec_p95 = parse_duration_ms(rec["Percentiles"]["P95"])
    t4_ok = (deg_p95 >= 40.0 and deg_mean >= 40.0 and 0 < rec_p95 < 25.0)
    record(
        "T4_PLOW_DETECTS_45MS_TRANSIT_LATENCY_BREACH_AND_RECOVERY",
        t4_ok,
        f"degraded_mean={deg_mean:.2f}ms, degraded_p95={deg_p95:.2f}ms, recovered_p95={rec_p95:.2f}ms",
    )

    # T5: Plow burst against token-bucket /api/v1/orders detects HTTP 429 rate-limit enforcement
    burst = run_plow(cid["Plow-Monitor"], "-c 6 -n 80 --rate 120 http://10.142.20.10:8080/api/v1/orders")
    b_2xx = burst["Summary"]["Counts"].get("2xx", 0)
    b_4xx = burst["Summary"]["Counts"].get("4xx", 0)
    _, api_stats_raw = dpy(cid["API-Origin"], "import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:8080/stats', timeout=3).read().decode())")
    api_stats = json.loads(api_stats_raw)
    t5_ok = (b_2xx >= 10 and b_4xx >= 20 and api_stats.get("orders_429", 0) == b_4xx)
    record(
        "T5_PLOW_BURST_QUANTIFIES_API_429_RATE_LIMIT",
        t5_ok,
        f"orders_2xx={b_2xx}, orders_4xx_429={b_4xx}, api_origin_429={api_stats.get('orders_429')}",
    )

    with open(os.path.join(CAP, "plow-baseline.json"), "w") as f:
        json.dump(base, f, indent=2)
    with open(os.path.join(CAP, "plow-degraded-45ms.json"), "w") as f:
        json.dump(deg, f, indent=2)
    with open(os.path.join(CAP, "plow-ratelimit-burst.json"), "w") as f:
        json.dump(burst, f, indent=2)
    with open(os.path.join(CAP, "api-origin-stats.json"), "w") as f:
        json.dump(api_stats, f, indent=2)

    # T6: Stop eBGP transit capture & prove HTTP :8080 across eBGP transit with 0 WAN packets
    time.sleep(0.8)
    api("POST", f"/v2/projects/{pid}/links/{transit_link['link_id']}/stop_capture", {})
    pcap_path = os.path.join(CAP, cap_file)
    with urllib.request.urlopen(f"{GNS3_SERVER}/v2/projects/{pid}/files/project-files/captures/{cap_file}", timeout=30) as r:
        with open(pcap_path, "wb") as f:
            f.write(r.read())
    st = parse_pcap_transit(pcap_path)
    t6_ok = (st["pcap_bytes"] > 2000 and st["http_pkts"] >= 100 and st["wan_pkts"] == 0)
    record(
        "T6_EBGP_TRANSIT_PCAP_HTTP_VERIFIED_ZERO_WAN",
        t6_ok,
        f"pcap_bytes={st['pcap_bytes']}, http_pkts={st['http_pkts']}, bgp_pkts={st['bgp_pkts']}, wan_pkts={st['wan_pkts']}",
    )

    passed = sum(1 for _, ok, _ in results if ok)
    summary = f"SUMMARY: {passed}/{len(results)} PASS"
    print(summary)
    with open(os.path.join(CAP, "verify-output.txt"), "w") as f:
        for n, ok, d in results:
            f.write(f"[{'PASS' if ok else 'FAIL'}] {n}: {d}\n")
        f.write(summary + "\n")
    sys.exit(0 if passed == len(results) else 1)


if __name__ == "__main__":
    main()
