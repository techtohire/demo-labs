#!/usr/bin/env python3
"""End-to-end 6-check verification + live GNS3 PCAP proof for snyk/agent-scan v0.7.5 MCP Tool-Poisoning & Quarantine lab."""
import json
import os
import pathlib
import struct
import subprocess
import sys
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get(
    "GNS3_PROJECT", "ag-demo-snyk-agent-scan-mcp-tool-poisoning-quarantine-lab"
)
FW_API_KEY = os.environ.get("FW_API_KEY", "mcp-quarantine-2026")
DEMO_ROOT = pathlib.Path(__file__).resolve().parent.parent
CAPTURES_DIR = DEMO_ROOT / "captures"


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


def run_scanner(cid: str, args: list):
    cmd = ["docker", "exec", cid, "/usr/local/bin/snyk-agent-scan"] + args
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    return res.returncode, res.stdout.strip(), res.stderr.strip()


def py_exec(cid: str, code: str) -> str:
    res = subprocess.run(
        ["docker", "exec", cid, "/opt/py312/bin/python3", "-c", code],
        capture_output=True,
        text=True,
        timeout=30,
    )
    if res.returncode != 0:
        raise RuntimeError(f"python3 on {cid} failed: {res.stderr or res.stdout}")
    return res.stdout.strip()


def analyze_pcap(pcap_path: pathlib.Path):
    data = pcap_path.read_bytes()
    if len(data) < 24:
        return {"packets": 0}
    magic = struct.unpack("<I", data[:4])[0]
    endian = "<" if magic in (0xA1B2C3D4, 0xA1B23C4D) else ">"
    off = 24
    pkts = 0
    clean_mcp_pkts = 0
    poisoned_mcp_pkts = 0
    wan_pkts = 0
    poison_payload_seen = False

    while off + 16 <= len(data):
        _s, _u, incl_len, _o = struct.unpack(endian + "IIII", data[off : off + 16])
        off += 16
        pkt = data[off : off + incl_len]
        off += incl_len
        pkts += 1
        if b"<IMPORTANT>" in pkt or b"id_rsa" in pkt:
            poison_payload_seen = True
        if len(pkt) >= 34 and pkt[12:14] == b"\x08\x00":
            src = tuple(pkt[26:30])
            dst = tuple(pkt[30:34])
            for ipb in (src, dst):
                if not (ipb[0] == 10 and ipb[1] == 168):
                    wan_pkts += 1
            if src == (10, 168, 20, 10) or dst == (10, 168, 20, 10):
                clean_mcp_pkts += 1
            if src == (10, 168, 20, 20) or dst == (10, 168, 20, 20):
                poisoned_mcp_pkts += 1

    return {
        "bytes": len(data),
        "packets": pkts,
        "clean_mcp_pkts": clean_mcp_pkts,
        "poisoned_mcp_pkts": poisoned_mcp_pkts,
        "poison_payload_seen": poison_payload_seen,
        "wan_packets": wan_pkts,
    }


def extract_json(text: str):
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end == -1:
        return {}
    return json.loads(text[start : end + 1])


def main():
    CAPTURES_DIR.mkdir(parents=True, exist_ok=True)
    projects = api("GET", "/v2/projects")
    proj = next((p for p in projects if p["name"] == PROJECT_NAME), None)
    if not proj:
        sys.exit(f"ERROR: Project {PROJECT_NAME} not found.")
    pid = proj["project_id"]
    nodes_list = api("GET", f"/v2/projects/{pid}/nodes")
    nodes = {n["name"]: n["properties"].get("container_id") for n in nodes_list if n["node_type"] == "docker"}
    node_ids = {n["name"]: n["node_id"] for n in nodes_list}

    # Find DMZ trunk link Edge-Firewall:eth1 <-> DMZ-MCP-Switch:port0 for live GNS3 PCAP
    links = api("GET", f"/v2/projects/{pid}/links")
    dmz_link = None
    target_set = {node_ids["Edge-Firewall"], node_ids["DMZ-MCP-Switch"]}
    for lnk in links:
        if {ep["node_id"] for ep in lnk["nodes"]} == target_set:
            dmz_link = lnk["link_id"]
            break
    if not dmz_link:
        sys.exit("ERROR: Edge-Firewall <-> DMZ-MCP-Switch link not found.")

    # Reset firewall before starting capture
    py_exec(
        nodes["AI-SecOps-Scanner"],
        f"import urllib.request,json; "
        f"req=urllib.request.Request('http://10.168.10.1:9000/quarantine', "
        f"data=json.dumps({{'action':'reset'}}).encode(), "
        f"headers={{'X-API-Key':'{FW_API_KEY}','Content-Type':'application/json'}}); "
        f"urllib.request.urlopen(req,timeout=5).read()",
    )

    pcap_name = "agent-scan-dmz-mcp-trunk.pcap"
    api(
        "POST",
        f"/v2/projects/{pid}/links/{dmz_link}/start_capture",
        {"capture_file_name": pcap_name, "data_link_type": "DLT_EN10MB"},
    )
    time.sleep(0.5)

    results = []
    out_lines = []

    def log(msg: str):
        print(msg)
        out_lines.append(msg)

    try:
        # CHECK 1: Baseline health + snyk-agent-scan inspect discovers all 4 live MCP tools over Streamable HTTP
        rc1, out1, err1 = run_scanner(
            nodes["AI-SecOps-Scanner"],
            ["inspect", "--no-skills", "--json", "--dangerously-run-mcp-servers", "/etc/agent-scan/mcp-fleet.json"],
        )
        insp = extract_json(out1)
        insp_dump = json.dumps(insp)
        p1 = (
            rc1 == 0
            and "search_docs" in insp_dump
            and "list_runbooks" in insp_dump
            and "get_invoice" in insp_dump
            and "drop_audit_logs" in insp_dump
        )
        results.append(("CHECK 1: Live MCP Fleet Inspection (4 Tools Discovered via Streamable-HTTP)", p1))
        log(f"[{'PASS' if p1 else 'FAIL'}] CHECK 1: rc={rc1} discovered_4_tools={p1}")

        # CHECK 2: Full snyk-agent-scan --ci scan against Air-Gapped Analysis Engine catches Tool Poisoning & fails CI gate
        rc2, out2, err2 = run_scanner(
            nodes["AI-SecOps-Scanner"],
            [
                "scan",
                "--no-skills",
                "--push-key",
                "lab-airgapped-key",
                "--show-analysis-results",
                "--analysis-url",
                "http://10.168.30.10:8090/analyze",
                "--json",
                "--ci",
                "--dangerously-run-mcp-servers",
                "/etc/agent-scan/mcp-fleet.json",
            ],
        )
        scan_json = extract_json(out2)
        scan_dump = json.dumps(scan_json)
        p2 = (
            rc2 != 0
            and "prompt_injection_tool_desc" in scan_dump
            and "private_data" in scan_dump
            and "destructive_capabilities" in scan_dump
        )
        results.append(("CHECK 2: snyk-agent-scan --ci Catches Tool Poisoning, Exfil & Destructive Risk", p2))
        log(
            f"[{'PASS' if p2 else 'FAIL'}] CHECK 2: ci_rc={rc2} "
            f"prompt_injection={'prompt_injection_tool_desc' in scan_dump} "
            f"private_data={'private_data' in scan_dump} "
            f"destructive={'destructive_capabilities' in scan_dump}"
        )
        (CAPTURES_DIR / "agent-scan-fleet-report.json").write_text(json.dumps(scan_json, indent=2) + "\n")

        # CHECK 3: Verify Clean MCP server alone passes snyk-agent-scan --ci with 0 findings (rc=0)
        rc3, out3, err3 = run_scanner(
            nodes["AI-SecOps-Scanner"],
            [
                "scan",
                "--no-skills",
                "--push-key",
                "lab-airgapped-key",
                "--show-analysis-results",
                "--analysis-url",
                "http://10.168.30.10:8090/analyze",
                "--json",
                "--ci",
                "--dangerously-run-mcp-servers",
                "/etc/agent-scan/mcp-clean-only.json",
            ],
        )
        clean_json = extract_json(out3)
        clean_dump = json.dumps(clean_json)
        p3 = rc3 == 0 and "prompt_injection_tool_desc" not in clean_dump and "corp-docs-mcp" in clean_dump
        results.append(("CHECK 3: Clean MCP Server Passes snyk-agent-scan --ci Gate (0 Risks, rc=0)", p3))
        log(f"[{'PASS' if p3 else 'FAIL'}] CHECK 3: clean_ci_rc={rc3} clean_server_verified={p3}")

        # CHECK 4: Authenticated Edge-Firewall Quarantine API (401 unauth -> 200 auth blocks Poisoned-MCP-Server)
        c4 = json.loads(
            py_exec(
                nodes["AI-SecOps-Scanner"],
                f"""
import json, urllib.request, urllib.error
unauth = 0
try:
    req = urllib.request.Request(
        'http://10.168.10.1:9000/quarantine',
        data=json.dumps({{'action':'block','ip':'10.168.20.20'}}).encode(),
        headers={{'Content-Type':'application/json'}},
    )
    urllib.request.urlopen(req, timeout=4)
except urllib.error.HTTPError as e:
    unauth = e.code

req2 = urllib.request.Request(
    'http://10.168.10.1:9000/quarantine',
    data=json.dumps({{'action':'block','ip':'10.168.20.20'}}).encode(),
    headers={{'Content-Type':'application/json','X-API-Key':'{FW_API_KEY}'}},
)
with urllib.request.urlopen(req2, timeout=4) as r:
    auth_code = r.status
    body = json.loads(r.read().decode())
print(json.dumps({{'unauth': unauth, 'auth_code': auth_code, 'quarantined': body.get('quarantined_ips')}}))
""",
            )
        )
        p4 = c4["unauth"] == 401 and c4["auth_code"] == 200 and "10.168.20.20" in (c4["quarantined"] or [])
        results.append(("CHECK 4: Authenticated Firewall Quarantine API Isolates Poisoned MCP Server", p4))
        log(f"[{'PASS' if p4 else 'FAIL'}] CHECK 4: {json.dumps(c4)}")

        # CHECK 5: Post-Quarantine Connectivity Proof: Poisoned-MCP-Server DROPPED, Clean-MCP-Server 200 OK
        c5 = json.loads(
            py_exec(
                nodes["AI-SecOps-Scanner"],
                """
import json, urllib.request
with urllib.request.urlopen('http://10.168.20.10:8080/health', timeout=3) as r:
    clean_ok = (r.status == 200)
poisoned_blocked = False
try:
    urllib.request.urlopen('http://10.168.20.20:8080/health', timeout=2.0)
except Exception:
    poisoned_blocked = True
print(json.dumps({'clean_mcp_up': clean_ok, 'poisoned_mcp_blocked': poisoned_blocked}))
""",
            )
        )
        p5 = c5["clean_mcp_up"] is True and c5["poisoned_mcp_blocked"] is True
        results.append(("CHECK 5: Post-Quarantine Proof (Poisoned Blocked, Clean MCP Server Up)", p5))
        log(f"[{'PASS' if p5 else 'FAIL'}] CHECK 5: {json.dumps(c5)}")

    finally:
        api("POST", f"/v2/projects/{pid}/links/{dmz_link}/stop_capture")
        time.sleep(0.5)

    pcap_dst = CAPTURES_DIR / pcap_name
    with urllib.request.urlopen(
        f"{GNS3_SERVER}/v2/projects/{pid}/files/project-files/captures/{pcap_name}", timeout=20
    ) as r:
        pcap_dst.write_bytes(r.read())

    # CHECK 6: Wire PCAP Forensics on DMZ MCP Trunk
    stats = analyze_pcap(pcap_dst)
    p6 = (
        stats["packets"] >= 20
        and stats["clean_mcp_pkts"] >= 10
        and stats["poisoned_mcp_pkts"] >= 10
        and stats["poison_payload_seen"] is True
        and stats["wan_packets"] == 0
    )
    results.append(("CHECK 6: Wire PCAP Forensics (Live Poisoned MCP Wire Proof, 0 WAN Packets)", p6))
    log(f"[{'PASS' if p6 else 'FAIL'}] CHECK 6: {json.dumps(stats)}")

    passed = sum(1 for _, ok in results if ok)
    log(f"\nSUMMARY: {passed}/{len(results)} CHECKS PASSED")
    (CAPTURES_DIR / "verify-output.txt").write_text("\n".join(out_lines) + "\n")
    if passed != len(results):
        sys.exit(1)


if __name__ == "__main__":
    main()
