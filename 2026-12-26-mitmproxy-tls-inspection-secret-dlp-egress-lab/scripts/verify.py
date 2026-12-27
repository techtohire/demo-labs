#!/usr/bin/env python3
"""End-to-end 6-check verification + live GNS3 PCAP proof for mitmproxy v12.3.2 TLS Inspection & DLP lab."""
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
    "GNS3_PROJECT", "ag-demo-mitmproxy-tls-inspection-secret-dlp-egress-lab"
)
DLP_API_KEY = os.environ.get("DLP_API_KEY", "mitm-dlp-policy-2026")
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


def py_exec(cid: str, code: str) -> str:
    res = subprocess.run(["docker", "exec", cid, "python3", "-c", code], capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"python3 on {cid} failed: {res.stderr or res.stdout}")
    return res.stdout.strip()


def dexec(cid: str, cmd: str) -> str:
    res = subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)
    return (res.stdout + res.stderr).strip()


def analyze_pcap(pcap_path: pathlib.Path):
    data = pcap_path.read_bytes()
    if len(data) < 24:
        return {"packets": 0}
    magic = struct.unpack("<I", data[:4])[0]
    endian = "<" if magic in (0xA1B2C3D4, 0xA1B23C4D) else ">"
    off = 24
    pkts = 0
    tls_443_from_proxy = 0
    direct_workstation_pkts = 0
    wan_pkts = 0
    secret_on_wire = False

    while off + 16 <= len(data):
        _s, _u, incl_len, _o = struct.unpack(endian + "IIII", data[off : off + 16])
        off += 16
        pkt = data[off : off + incl_len]
        off += incl_len
        pkts += 1
        if b"AKIAIOSFODNN7EXAMPLE" in pkt or b"sk-prod-9944-confidential-vault-key" in pkt:
            secret_on_wire = True
        if len(pkt) >= 34 and pkt[12:14] == b"\x08\x00":
            ihl = (pkt[14] & 0x0F) * 4
            proto = pkt[23]
            src = tuple(pkt[26:30])
            dst = tuple(pkt[30:34])
            for ipb in (src, dst):
                if not (ipb[0] == 10 and ipb[1] == 167):
                    wan_pkts += 1
            if src == (10, 167, 10, 10) or dst == (10, 167, 10, 10):
                direct_workstation_pkts += 1
            l4 = pkt[14 + ihl :]
            if proto == 6 and len(l4) >= 4:
                sport, dport = struct.unpack("!HH", l4[:4])
                if (sport == 443 or dport == 443) and (
                    src == (10, 167, 20, 10) or dst == (10, 167, 20, 10)
                ):
                    tls_443_from_proxy += 1

    return {
        "bytes": len(data),
        "packets": pkts,
        "tls_443_from_proxy": tls_443_from_proxy,
        "direct_workstation_pkts": direct_workstation_pkts,
        "wan_packets": wan_pkts,
        "secret_on_wire": secret_on_wire,
    }


HTTPS_HELPER = """
import http.client, json, socket, ssl

def proxy_https_post(path, body_obj, cafile, extra_headers=None):
    ctx = ssl.create_default_context(cafile=cafile)
    conn = http.client.HTTPSConnection('10.167.20.10', 8080, context=ctx, timeout=6)
    conn.set_tunnel('saas.external.lab', 443)
    hdrs = {'Content-Type': 'application/json', 'Host': 'saas.external.lab'}
    if extra_headers:
        hdrs.update(extra_headers)
    conn.request('POST', path, body=json.dumps(body_obj).encode(), headers=hdrs)
    resp = conn.getresponse()
    raw = resp.read().decode(errors='ignore')
    conn.close()
    try:
        parsed = json.loads(raw)
    except Exception:
        parsed = {'raw': raw}
    return resp.status, parsed
"""


def main():
    CAPTURES_DIR.mkdir(parents=True, exist_ok=True)
    projects = api("GET", "/v2/projects")
    proj = next((p for p in projects if p["name"] == PROJECT_NAME), None)
    if not proj:
        sys.exit(f"ERROR: Project {PROJECT_NAME} not found.")
    pid = proj["project_id"]
    nodes_list = api("GET", f"/v2/projects/{pid}/nodes")
    nodes = {n["name"]: n["properties"]["container_id"] for n in nodes_list}
    node_ids = {n["name"]: n["node_id"] for n in nodes_list}

    # Find External link Edge-Firewall:eth2 <-> External-SaaS-API:eth0 for PCAP
    links = api("GET", f"/v2/projects/{pid}/links")
    ext_link = None
    target_set = {node_ids["Edge-Firewall"], node_ids["External-SaaS-API"]}
    for lnk in links:
        if {ep["node_id"] for ep in lnk["nodes"]} == target_set:
            ext_link = lnk["link_id"]
            break
    if not ext_link:
        sys.exit("ERROR: Edge-Firewall <-> External-SaaS-API link not found.")

    # Reset DLP policy & logs for idempotency
    py_exec(
        nodes["Corp-Workstation"],
        f"import urllib.request,json; "
        f"req=urllib.request.Request('http://10.167.20.10:9090/dlp-policy', "
        f"data=json.dumps({{'action':'reset'}}).encode(), "
        f"headers={{'X-API-Key':'{DLP_API_KEY}','Content-Type':'application/json'}}); "
        f"urllib.request.urlopen(req,timeout=5).read()",
    )
    dexec(nodes["External-SaaS-API"], "rm -f /var/log/saas-received.jsonl")
    dexec(nodes["Mitmproxy-TLS-Gateway"], "rm -f /var/log/mitmproxy-dlp.jsonl")

    pcap_name = "mitmproxy-external-egress.pcap"
    api(
        "POST",
        f"/v2/projects/{pid}/links/{ext_link}/start_capture",
        {"capture_file_name": pcap_name, "data_link_type": "DLT_EN10MB"},
    )
    time.sleep(0.5)

    results = []
    out_lines = []

    def log(msg: str):
        print(msg)
        out_lines.append(msg)

    try:
        # CHECK 1: Direct bypass dropped + untrusted client CA rejected
        c1 = json.loads(
            py_exec(
                nodes["Corp-Workstation"],
                HTTPS_HELPER
                + """
direct_dropped = False
try:
    s = socket.create_connection(('10.167.30.10', 443), timeout=2.0)
    s.close()
except Exception:
    direct_dropped = True

untrusted_rejected = False
err_msg = ''
try:
    proxy_https_post('/api/upload', {'doc': 'test'}, cafile='/etc/saas-ca.pem')
except ssl.SSLCertVerificationError as e:
    untrusted_rejected = True
    err_msg = str(e)[:80]
except Exception as e:
    err_msg = repr(e)[:80]
    if 'CERTIFICATE_VERIFY_FAILED' in err_msg:
        untrusted_rejected = True

print(json.dumps({'direct_dropped': direct_dropped, 'untrusted_rejected': untrusted_rejected, 'err': err_msg}))
""",
            )
        )
        p1 = c1["direct_dropped"] is True and c1["untrusted_rejected"] is True
        results.append(("CHECK 1: Hairpin Bypass Blocked & Untrusted Client CA Rejected", p1))
        log(f"[{'PASS' if p1 else 'FAIL'}] CHECK 1: {json.dumps(c1)}")

        # CHECK 2: Clean HTTPS upload inspected, header-tagged & delivered with full dual-leg TLS verification
        c2 = json.loads(
            py_exec(
                nodes["Corp-Workstation"],
                HTTPS_HELPER
                + """
code, body = proxy_https_post(
    '/api/upload',
    {'doc': 'quarterly-summary', 'public': True},
    cafile='/etc/mitmproxy-ca-cert.pem',
)
print(json.dumps({'status': code, 'body': body}))
""",
            )
        )
        p2 = (
            c2["status"] == 200
            and c2["body"].get("received") is True
            and c2["body"].get("dlp_header") == "mitmproxy-12.3.2"
            and c2["body"].get("peer_ip") == "10.167.20.10"
        )
        results.append(("CHECK 2: Clean HTTPS Inspected, Tagged & Delivered via Dual-Leg TLS", p2))
        log(f"[{'PASS' if p2 else 'FAIL'}] CHECK 2: {json.dumps(c2)}")

        # CHECK 3: AWS Key & Prod Bearer Token blocked inside TLS with HTTP 403
        c3 = json.loads(
            py_exec(
                nodes["Corp-Workstation"],
                HTTPS_HELPER
                + """
c_aws, b_aws = proxy_https_post(
    '/api/upload',
    {'note': 'backup', 'aws_key': 'AKIAIOSFODNN7EXAMPLE'},
    cafile='/etc/mitmproxy-ca-cert.pem',
)
c_tok, b_tok = proxy_https_post(
    '/api/upload',
    {'note': 'sync'},
    cafile='/etc/mitmproxy-ca-cert.pem',
    extra_headers={'Authorization': 'Bearer sk-prod-9944-confidential-vault-key'},
)
print(json.dumps({
    'aws_status': c_aws, 'aws_rule': b_aws.get('rule'),
    'tok_status': c_tok, 'tok_rule': b_tok.get('rule'),
}))
""",
            )
        )
        p3 = (
            c3["aws_status"] == 403
            and c3["aws_rule"] == "aws_access_key_id"
            and c3["tok_status"] == 403
            and c3["tok_rule"] == "prod_bearer_secret"
        )
        results.append(("CHECK 3: Encrypted AWS Key & Prod Bearer Secret Blocked (HTTP 403)", p3))
        log(f"[{'PASS' if p3 else 'FAIL'}] CHECK 3: {json.dumps(c3)}")

        # CHECK 4: Authenticated Dynamic DLP Policy Reload (401 unauth -> 200 auth -> hot-block Project-Orion-X99)
        c4 = json.loads(
            py_exec(
                nodes["Corp-Workstation"],
                HTTPS_HELPER
                + f"""
import urllib.request, urllib.error
c_before, _ = proxy_https_post('/api/upload', {{'project': 'Project-Orion-X99'}}, cafile='/etc/mitmproxy-ca-cert.pem')

unauth_code = 0
try:
    req = urllib.request.Request(
        'http://10.167.20.10:9090/dlp-policy',
        data=json.dumps({{'action':'add_rule','id':'custom_project_orion','pattern':'Project-Orion-X99'}}).encode(),
        headers={{'Content-Type':'application/json'}},
    )
    urllib.request.urlopen(req, timeout=4)
except urllib.error.HTTPError as e:
    unauth_code = e.code

req2 = urllib.request.Request(
    'http://10.167.20.10:9090/dlp-policy',
    data=json.dumps({{'action':'add_rule','id':'custom_project_orion','pattern':'Project-Orion-X99'}}).encode(),
    headers={{'Content-Type':'application/json','X-API-Key':'{DLP_API_KEY}'}},
)
with urllib.request.urlopen(req2, timeout=4) as r:
    auth_code = r.status

c_after, b_after = proxy_https_post('/api/upload', {{'project': 'Project-Orion-X99'}}, cafile='/etc/mitmproxy-ca-cert.pem')
print(json.dumps({{
    'before': c_before, 'unauth_api': unauth_code, 'auth_api': auth_code,
    'after': c_after, 'after_rule': b_after.get('rule'),
}}))
""",
            )
        )
        p4 = (
            c4["before"] == 200
            and c4["unauth_api"] == 401
            and c4["auth_api"] == 200
            and c4["after"] == 403
            and c4["after_rule"] == "custom_project_orion"
        )
        results.append(("CHECK 4: Authenticated Dynamic DLP Policy Hot-Reload", p4))
        log(f"[{'PASS' if p4 else 'FAIL'}] CHECK 4: {json.dumps(c4)}")

        # CHECK 5: Zero secret leakage on External-SaaS-API + structured Mitmproxy DLP JSONL log
        saas_raw = dexec(nodes["External-SaaS-API"], "cat /var/log/saas-received.jsonl 2>/dev/null || true")
        dlp_raw = dexec(nodes["Mitmproxy-TLS-Gateway"], "cat /var/log/mitmproxy-dlp.jsonl 2>/dev/null || true")
        saas_rows = [json.loads(l) for l in saas_raw.splitlines() if l.strip().startswith("{")]
        dlp_rows = [json.loads(l) for l in dlp_raw.splitlines() if l.strip().startswith("{")]
        leaked = ("AKIAIOSFODNN7EXAMPLE" in saas_raw) or ("sk-prod-9944-confidential-vault-key" in saas_raw)
        blocks = [r for r in dlp_rows if r.get("action") == "BLOCK"]
        allows = [r for r in dlp_rows if r.get("action") == "ALLOW"]
        p5 = (not leaked) and len(saas_rows) == 2 and len(blocks) == 3 and len(allows) == 2
        results.append(("CHECK 5: Zero Secrets on External SaaS + Structured DLP Audit JSONL", p5))
        log(
            f"[{'PASS' if p5 else 'FAIL'}] CHECK 5: saas_received={len(saas_rows)} "
            f"leaked_secrets={leaked} dlp_blocks={len(blocks)} dlp_allows={len(allows)}"
        )

        (CAPTURES_DIR / "mitmproxy-dlp-sample.jsonl").write_text(dlp_raw.strip() + "\n")

    finally:
        api("POST", f"/v2/projects/{pid}/links/{ext_link}/stop_capture")
        time.sleep(0.5)

    pcap_dst = CAPTURES_DIR / pcap_name
    with urllib.request.urlopen(
        f"{GNS3_SERVER}/v2/projects/{pid}/files/project-files/captures/{pcap_name}", timeout=20
    ) as r:
        pcap_dst.write_bytes(r.read())

    # CHECK 6: Wire PCAP Forensics
    stats = analyze_pcap(pcap_dst)
    p6 = (
        stats["packets"] >= 15
        and stats["tls_443_from_proxy"] >= 15
        and stats["direct_workstation_pkts"] == 0
        and stats["wan_packets"] == 0
        and stats["secret_on_wire"] is False
    )
    results.append(("CHECK 6: Wire PCAP Forensics (Proxy-Only TLS :443, 0 Bypass, 0 Secrets, 0 WAN)", p6))
    log(f"[{'PASS' if p6 else 'FAIL'}] CHECK 6: {json.dumps(stats)}")

    passed = sum(1 for _, ok in results if ok)
    log(f"\nSUMMARY: {passed}/{len(results)} CHECKS PASSED")
    (CAPTURES_DIR / "verify-output.txt").write_text("\n".join(out_lines) + "\n")
    if passed != len(results):
        sys.exit(1)


if __name__ == "__main__":
    main()
