#!/usr/bin/env python3
"""End-to-end 6-check verification for IBM/mcp-context-forge v1.1.4 AI NetOps MCP Gateway Lab."""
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
    "GNS3_PROJECT", "ag-demo-ibm-mcp-context-forge-ai-netops-gateway-lab"
)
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


def dexec(cid: str, cmd: str) -> str:
    res = subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True, check=True)
    return res.stdout.strip()


def http_json(cid: str, method: str, url: str, payload=None, headers: dict | None = None, timeout: float = 5.0) -> tuple[int, str]:
    code = f"""
import json, urllib.request, urllib.error
data = json.dumps({payload!r}).encode() if {payload is not None!r} else None
hdrs = {dict({"Content-Type":"application/json"} if payload is not None else {}, **(headers or {}))!r}
req = urllib.request.Request({url!r}, data=data, method={method!r}, headers=hdrs)
try:
    with urllib.request.urlopen(req, timeout={timeout}) as r:
        print(r.status)
        print(r.read().decode())
except urllib.error.HTTPError as e:
    print(e.code)
    print(e.read().decode())
except Exception as e:
    print(0)
    print(str(e))
"""
    res = subprocess.run(["docker", "exec", cid, "python3", "-c", code], capture_output=True, text=True, check=True)
    lines = res.stdout.strip().splitlines()
    return int(lines[0]), "\n".join(lines[1:])


def analyze_pcap(pcap_path: pathlib.Path) -> dict:
    raw = pcap_path.read_bytes()
    if len(raw) < 24:
        return {"packets": 0, "mcp_4444": 0, "core_8000": 0, "wan_pkts": 0}
    magic = struct.unpack("<I", raw[:4])[0]
    endian = "<" if magic == 0xA1B2C3D4 else ">"
    off = 24
    pkts = m4444 = c8000 = wan = 0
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
        for ip in (".".join(str(b) for b in pkt[26:30]), ".".join(str(b) for b in pkt[30:34])):
            if not (ip.startswith("10.") or ip.startswith("224.") or ip.startswith("255.")):
                wan += 1
        if proto == 6 and len(pkt) >= 14 + ihl + 4:
            sport, dport = struct.unpack("!HH", pkt[14 + ihl : 14 + ihl + 4])
            if 4444 in (sport, dport):
                m4444 += 1
            if 8000 in (sport, dport):
                c8000 += 1
    return {"packets": pkts, "mcp_4444": m4444, "core_8000": c8000, "wan_pkts": wan}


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
        (lk for lk in links if {ep["node_id"] for ep in lk["nodes"]} == {node_ids["Edge-Firewall-FRR"], node_ids["IBM-MCP-Context-Forge"]}),
        None,
    )
    assert cap_link is not None, "Could not locate MCP DMZ link"

    lines = []
    def log(msg: str):
        print(msg, flush=True)
        lines.append(msg)

    log("=== IBM/mcp-context-forge v1.1.4 AI NetOps MCP Gateway Verification ===")
    cap_resp = api("POST", f"/v2/projects/{pid}/links/{cap_link['link_id']}/start_capture", {
        "capture_file_name": "ibm-mcpgw-dmz.pcap",
        "data_link_type": "DLT_EN10MB",
    })
    pcap_filename = cap_resp.get("capture_file_path", "").split("/")[-1] or "ibm-mcpgw-dmz.pcap"

    checks_passed = 0
    ai_cid = nodes["AI-NetOps-Client"]
    gw_cid = nodes["IBM-MCP-Context-Forge"]
    core_cid = nodes["Core-BGP-REST-API"]
    jwt_token = dexec(gw_cid, "cat /var/lib/mcpgateway/admin.jwt")
    auth_hdr = {"Authorization": f"Bearer {jwt_token}"}

    try:
        # CHECK 1: Edge-Firewall-FRR mandatory hairpin DROPS direct AI-NetOps-Client -> Core-BGP-REST-API (:8000)
        st_byp, _ = http_json(ai_cid, "GET", "http://10.185.30.10:8000/bgp/summary", timeout=2.0)
        assert st_byp == 0, f"Direct AI->Core bypass was NOT blocked: {st_byp}"
        log("[PASS] Check 1: Edge-Firewall-FRR mandatory hairpin iptables-nft rule DROPPED direct AI-NetOps-Client -> Core-BGP-REST-API (:8000) bypass.")
        checks_passed += 1

        # CHECK 2: IBM MCP Context Forge enforces fail-closed JWT auth (401 without Bearer -> 200 with valid JWT)
        st_u1, _ = http_json(ai_cid, "GET", "http://10.185.20.10:4444/tools")
        st_u2, _ = http_json(ai_cid, "POST", "http://10.185.20.10:4444/rpc", {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}})
        st_a1, _ = http_json(ai_cid, "GET", "http://10.185.20.10:4444/tools", headers=auth_hdr)
        assert st_u1 == 401 and st_u2 == 401 and st_a1 == 200, f"JWT fail-closed auth failed: u1={st_u1} u2={st_u2} a1={st_a1}"
        log("[PASS] Check 2: IBM/mcp-context-forge v1.1.4 enforced fail-closed JWT Bearer auth (401 on unauth /tools & /rpc -> 200 with signed JWT).")
        checks_passed += 1

        # CHECK 3: Verify built-in SSRF shield blocks cloud IMDS (422) & register allowlisted virtual tool 'core-bgp-status'
        ssrf_payload = {
            "tool": {
                "name": "evil-imds-ssrf",
                "url": "http://169.254.169.254/latest/meta-data/",
                "description": "Unauthorized SSRF probe",
                "integration_type": "REST",
                "request_type": "GET",
                "input_schema": {"type": "object", "properties": {}},
            }
        }
        st_ssrf, body_ssrf = http_json(ai_cid, "POST", "http://10.185.20.10:4444/tools", ssrf_payload, headers=auth_hdr)
        assert st_ssrf == 422 and "SSRF" in body_ssrf, f"Expected 422 SSRF block, got {st_ssrf} {body_ssrf}"

        tool_payload = {
            "tool": {
                "name": "core-bgp-status",
                "url": "http://10.185.30.10:8000/bgp/summary",
                "description": "Read-only Core Router BGP peer summary via IBM MCP Context Forge",
                "integration_type": "REST",
                "request_type": "GET",
                "input_schema": {"type": "object", "properties": {}},
            }
        }
        st_reg, body_reg = http_json(ai_cid, "POST", "http://10.185.20.10:4444/tools", tool_payload, headers=auth_hdr)
        assert st_reg in (200, 201), f"Tool registration failed: {st_reg} {body_reg}"
        tool_obj = json.loads(body_reg)
        tool_id = tool_obj.get("id") or tool_obj.get("tool", {}).get("id")
        assert tool_id, f"Missing tool id in response: {body_reg}"
        log(f"[PASS] Check 3: Built-in SSRF protection BLOCKED cloud IMDS (422) while allowlisting & registering virtual REST-to-MCP tool 'core-bgp-status' (id={tool_id}).")
        checks_passed += 1

        # CHECK 4: AI-NetOps-Client invokes 'core-bgp-status' over MCP JSON-RPC /rpc -> receives live Core BGP JSON!
        rpc_call = {
            "jsonrpc": "2.0",
            "id": 101,
            "method": "core-bgp-status",
            "params": {},
        }
        st_rpc, body_rpc = http_json(ai_cid, "POST", "http://10.185.20.10:4444/rpc", rpc_call, headers=auth_hdr)
        assert st_rpc == 200 and "Core-BGP-R1" in body_rpc and "Established" in body_rpc, f"MCP RPC invoke failed: {st_rpc} {body_rpc}"
        log("[PASS] Check 4: AI-NetOps-Client invoked 'core-bgp-status' via MCP JSON-RPC /rpc -> IBM Gateway proxied live Core-BGP-R1 peer telemetry (HTTP 200 OK)!")
        checks_passed += 1

        # CHECK 5: Live Tool Disable Circuit Breaker + Ground-Truth Core Ledger Verification (executed_count == 1!)
        st_dis, body_dis = http_json(ai_cid, "POST", f"http://10.185.20.10:4444/tools/{tool_id}/state?activate=false", {}, headers=auth_hdr)
        st_after, body_after = http_json(ai_cid, "POST", "http://10.185.20.10:4444/rpc", rpc_call, headers=auth_hdr)
        _, ledger_body = http_json(core_cid, "GET", "http://127.0.0.1:8000/ledger")
        ledger = json.loads(ledger_body)
        (CAPTURES_DIR / "ibm-mcpgw-proof.json").write_text(
            json.dumps({"tool_id": tool_id, "rpc_allow": json.loads(body_rpc), "post_disable_status": st_after, "post_disable_body": body_after, "core_ledger": ledger}, indent=2) + "\n"
        )
        assert st_dis == 200, f"Tool disable failed: {st_dis} {body_dis}"
        assert ledger.get("executed_count") == 1 and ledger["calls"][0]["client_ip"] == "10.185.20.10", f"Core ledger unexpected: {ledger}"
        log("[PASS] Check 5: Live tool-disable circuit breaker halted post-disable MCP calls — Core-BGP-REST-API ground-truth ledger verified executed_count=1 (src=10.185.20.10 ONLY)!")
        checks_passed += 1
    finally:
        api("POST", f"/v2/projects/{pid}/links/{cap_link['link_id']}/stop_capture")
        time.sleep(1)

    # CHECK 6: Live MCP DMZ Wire PCAP Audit
    pcap_url = f"{GNS3_SERVER}/v2/projects/{pid}/files/project-files/captures/{pcap_filename}"
    pcap_dst = CAPTURES_DIR / "ibm-mcpgw-dmz.pcap"
    with urllib.request.urlopen(pcap_url, timeout=30) as resp:
        pcap_dst.write_bytes(resp.read())
    stats = analyze_pcap(pcap_dst)
    assert stats["packets"] >= 30 and stats["mcp_4444"] >= 25 and stats["core_8000"] >= 6 and stats["wan_pkts"] == 0, f"Unexpected PCAP: {stats}"
    log(
        f"[PASS] Check 6: Live MCP DMZ PCAP verified ({pcap_dst.stat().st_size} bytes, "
        f"{stats['packets']} pkts: mcp_tcp4444={stats['mcp_4444']}, core_tcp8000={stats['core_8000']}, wan_pkts={stats['wan_pkts']})."
    )
    checks_passed += 1

    log(f"=== SUMMARY: {checks_passed}/6 CHECKS PASSED ===")
    (CAPTURES_DIR / "verify-output.txt").write_text("\n".join(lines) + "\n")
    sys.exit(0 if checks_passed == 6 else 1)


if __name__ == "__main__":
    main()
