#!/usr/bin/env python3
"""End-to-end 6-check verification for openconfig/gnmic v0.50.0 + Real Arista cEOS 4.37.0F gNMI Automation Lab."""
import json
import os
import pathlib
import struct
import subprocess
import sys
import time
import urllib.parse
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get(
    "GNS3_PROJECT", "ag-demo-gnmic-arista-ceos-gnmi-streaming-telemetry-automation-lab"
)
CEOS_PASSWORD = os.environ.get("CEOS_PASSWORD", "admin")
DEMO_ROOT = pathlib.Path(__file__).resolve().parent.parent
CAPTURES_DIR = DEMO_ROOT / "captures"
CAPTURES_DIR.mkdir(parents=True, exist_ok=True)


def api(method: str, path: str, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        f"{GNS3_SERVER}{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data else {},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read()
        return json.loads(raw.decode()) if raw else {}


def dexec(cid: str, cmd: str, check: bool = True) -> str:
    res = subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)
    if check and res.returncode != 0:
        raise RuntimeError(f"docker exec failed ({res.returncode}): {res.stderr or res.stdout}")
    return (res.stdout + res.stderr).strip()


def prom_query(prom_cid: str, expr: str) -> list:
    qs = urllib.parse.urlencode({"query": expr})
    code = f"import urllib.request; print(urllib.request.urlopen('http://127.0.0.1:9090/api/v1/query?{qs}', timeout=10).read().decode())"
    res = subprocess.run(["docker", "exec", prom_cid, "python3", "-c", code], capture_output=True, text=True, check=True)
    data = json.loads(res.stdout.strip())
    assert data.get("status") == "success", f"PromQL error: {data}"
    return data["data"]["result"]


def analyze_pcap(pcap_path: pathlib.Path) -> dict:
    raw = pcap_path.read_bytes()
    if len(raw) < 24:
        return {"packets": 0, "gnmi_6030": 0, "wan_pkts": 0}
    magic = struct.unpack("<I", raw[:4])[0]
    endian = "<" if magic == 0xA1B2C3D4 else ">"
    off = 24
    pkts = gnmi = wan = 0
    while off + 16 <= len(raw):
        _, _, incl_len, _ = struct.unpack(endian + "IIII", raw[off : off + 16])
        off += 16
        pkt = raw[off : off + incl_len]
        off += incl_len
        pkts += 1
        if len(pkt) < 34 or struct.unpack("!H", pkt[12:14])[0] != 0x0800:
            continue
        ihl = (pkt[14] & 0x0F) * 4
        proto = pkt[23]
        src_ip = ".".join(str(b) for b in pkt[26:30])
        dst_ip = ".".join(str(b) for b in pkt[30:34])
        for ip in (src_ip, dst_ip):
            if not (ip.startswith("10.") or ip.startswith("224.") or ip.startswith("255.")):
                wan += 1
        if proto == 6 and len(pkt) >= 14 + ihl + 4:
            sport, dport = struct.unpack("!HH", pkt[14 + ihl : 14 + ihl + 4])
            if 6030 in (sport, dport):
                gnmi += 1
    return {"packets": pkts, "gnmi_6030": gnmi, "wan_pkts": wan}


def main():
    proj = next((p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME), None)
    if not proj:
        sys.exit(f"ERROR: Project {PROJECT_NAME} not found.")
    pid = proj["project_id"]
    nodes_list = api("GET", f"/v2/projects/{pid}/nodes")
    nodes = {n["name"]: n["properties"].get("container_id") for n in nodes_list}
    node_ids = {n["name"]: n["node_id"] for n in nodes_list}
    links = api("GET", f"/v2/projects/{pid}/links")

    cap_link = next(
        (lk for lk in links if {ep["node_id"] for ep in lk["nodes"]} == {node_ids["Mgmt-Firewall-FRR"], node_ids["cEOS-Mgmt-Switch"]}),
        None,
    )
    assert cap_link is not None, "Could not locate Mgmt-Firewall <-> cEOS-Mgmt-Switch link"

    lines = []
    def log(msg: str):
        print(msg, flush=True)
        lines.append(msg)

    log("=== openconfig/gnmic v0.50.0 + Real Arista cEOS 4.37.0F gNMI Automation Verification ===")
    cap_resp = api("POST", f"/v2/projects/{pid}/links/{cap_link['link_id']}/start_capture", {
        "capture_file_name": "gnmic-ceos-oob.pcap",
        "data_link_type": "DLT_EN10MB",
    })
    pcap_filename = cap_resp.get("capture_file_path", "").split("/")[-1] or "gnmic-ceos-oob.pcap"

    checks_passed = 0
    try:
        hub = nodes["gNMIc-Automation-Hub"]
        prom = nodes["Prometheus-TSDB"]

        # CHECK 1: OOB Mgmt Firewall Drops Unauthorized Direct gNMI :6030 Access from Prometheus-TSDB
        unauth_rc = subprocess.run(
            ["docker", "exec", prom, "python3", "-c",
             "import socket,sys; s=socket.socket(); s.settimeout(1.5); sys.exit(0 if s.connect_ex(('10.179.20.11',6030))==0 else 1)"],
            capture_output=True,
        ).returncode
        assert unauth_rc != 0, "Unauthorized host reached cEOS gNMI :6030!"
        log("[PASS] Check 1: Mgmt-Firewall-FRR DROPPED unauthorized direct gNMI :6030 access from Prometheus-TSDB (10.179.10.20).")
        checks_passed += 1

        # CHECK 2: gnmic capabilities Discovers Live OpenConfig YANG Models on Both Real Arista cEOS Leaves
        caps_out = dexec(
            hub,
            f"/usr/local/bin/gnmic -a 10.179.20.11:6030,10.179.20.12:6030 -u admin -p '{CEOS_PASSWORD}' --insecure capabilities --format json",
        )
        assert "openconfig-interfaces" in caps_out and "10.179.20.11:6030" in caps_out and "10.179.20.12:6030" in caps_out, f"Capabilities failed:\n{caps_out[:400]}"
        log("[PASS] Check 2: gnmic capabilities discovered native OpenConfig YANG models (openconfig-interfaces) on both real Arista cEOS 4.37.0F leaves.")
        checks_passed += 1

        # CHECK 3: Declarative gnmic set Pushes Live OpenConfig Ethernet2 Descriptions Across Both cEOS Leaves
        # Note: Arista cEOS Octa agent waits for Sysdb system-init (up to 5m on cold cEOS-lab boot) before enabling SetRequest.
        set_out = ""
        for _ in range(120):
            rset = subprocess.run(
                [
                    "docker", "exec", hub, "/usr/local/bin/gnmic",
                    "-a", "10.179.20.11:6030,10.179.20.12:6030", "-u", "admin", "-p", CEOS_PASSWORD, "--insecure",
                    "set", "--update-path", "/interfaces/interface[name=Ethernet2]/config/description",
                    "--update-value", "Automated-via-gNMIc-v0.50-ZeroTouch", "--format", "json",
                ],
                capture_output=True, text=True,
            )
            if rset.returncode == 0 and "UPDATE" in rset.stdout:
                set_out = rset.stdout
                break
            time.sleep(3.0)
        assert "UPDATE" in set_out, f"gnmic set failed:\n{rset.stdout}\n{rset.stderr}"
        log("[PASS] Check 3: gnmic set pushed declarative OpenConfig gNMI update (description='Automated-via-gNMIc-v0.50-ZeroTouch') to both cEOS leaves.")
        checks_passed += 1

        # CHECK 4: gnmic get Confirms Live Running Description & UP Oper-Status on Both cEOS Leaves
        get_out = dexec(
            hub,
            f"/usr/local/bin/gnmic -a 10.179.20.11:6030,10.179.20.12:6030 -u admin -p '{CEOS_PASSWORD}' --insecure get "
            "--path '/interfaces/interface[name=Ethernet2]/state/description' --path '/interfaces/interface[name=Ethernet2]/state/oper-status' --format json",
        )
        assert get_out.count("Automated-via-gNMIc-v0.50-ZeroTouch") >= 2 and get_out.count('"UP"') >= 2, f"gnmic get mismatch:\n{get_out}"
        (CAPTURES_DIR / "gnmic-get-state.json").write_text(get_out + "\n")
        log("[PASS] Check 4: gnmic get confirmed updated OpenConfig description & oper-status='UP' across both cEOS-Leaf1 & cEOS-Leaf2.")
        checks_passed += 1

        # CHECK 5: Live Streaming Telemetry (gnmic subscribe -> :9804 -> Prometheus TSDB) Captures Real Fabric Ping Delta!
        def get_in_pkts() -> dict[str, float]:
            res = prom_query(prom, '{__name__=~"gnmic_ceos.*in_unicast_pkts|gnmic_ceos.*in_pkts"}')
            out = {}
            for r in res:
                src = r["metric"].get("source", r["metric"].get("target", ""))
                out[src] = max(out.get(src, 0.0), float(r["value"][1]))
            return out

        before = {}
        for _ in range(20):
            before = get_in_pkts()
            if len(before) >= 2:
                break
            time.sleep(1.5)
        assert len(before) >= 2, f"Prometheus TSDB did not receive gNMIc streaming metrics for both cEOS leaves: {before}"

        # Send 25 live ICMP pings across the real Arista cEOS Ethernet1 fabric link!
        subprocess.run(
            ["docker", "exec", nodes["cEOS-Leaf1"], "Cli", "-p", "15", "-c", "ping 10.179.12.2 repeat 25"],
            capture_output=True, text=True, check=True,
        )

        after = {}
        delta_ok = False
        for _ in range(15):
            time.sleep(1.5)
            after = get_in_pkts()
            if all(after.get(k, 0) >= before[k] + 10 for k in before):
                delta_ok = True
                break
        assert delta_ok, f"Prometheus streaming counters did not reflect cEOS fabric ping delta: before={before} after={after}"
        (CAPTURES_DIR / "prometheus-gnmi-telemetry.json").write_text(json.dumps({"before": before, "after": after}, indent=2) + "\n")
        log(f"[PASS] Check 5: Live gNMI streaming telemetry -> Prometheus TSDB verified real cEOS Ethernet1 traffic delta (before={before} -> after={after}).")
        checks_passed += 1
    finally:
        api("POST", f"/v2/projects/{pid}/links/{cap_link['link_id']}/stop_capture")
        time.sleep(1)

    # CHECK 6: Live OOB gNMI Wire PCAP Audit
    pcap_url = f"{GNS3_SERVER}/v2/projects/{pid}/files/project-files/captures/{pcap_filename}"
    pcap_dst = CAPTURES_DIR / "gnmic-ceos-oob.pcap"
    with urllib.request.urlopen(pcap_url, timeout=30) as resp:
        pcap_dst.write_bytes(resp.read())
    stats = analyze_pcap(pcap_dst)
    assert stats["packets"] >= 40 and stats["gnmi_6030"] >= 30 and stats["wan_pkts"] == 0, f"Unexpected PCAP stats: {stats}"
    log(
        f"[PASS] Check 6: Live OOB gNMI PCAP verified ({pcap_dst.stat().st_size} bytes, "
        f"{stats['packets']} pkts: gnmi_tcp6030={stats['gnmi_6030']}, wan_pkts={stats['wan_pkts']})."
    )
    checks_passed += 1

    log(f"=== SUMMARY: {checks_passed}/6 CHECKS PASSED ===")
    (CAPTURES_DIR / "verify-output.txt").write_text("\n".join(lines) + "\n")
    sys.exit(0 if checks_passed == 6 else 1)


if __name__ == "__main__":
    main()
