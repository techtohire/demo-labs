#!/usr/bin/env python3
"""Automated 6-Check Verification for Ghostunnel v1.12.0 Zero-Trust mTLS Proxy Lab."""
import json
import os
import socket
import struct
import subprocess
import sys
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT_NAME", "ag-demo-ghostunnel-mtls-zero-trust-legacy-service-proxy")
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


def dexec_py(cid: str, code: str):
    p = subprocess.run(["docker", "exec", cid, "python3", "-c", code], capture_output=True, text=True)
    return p.returncode, (p.stdout + p.stderr).strip()


def mtls_get(cli_cid: str, cert: str | None = None, key: str | None = None) -> tuple[bool, str]:
    code = (
        "import json, ssl, urllib.request\n"
        "ctx = ssl.create_default_context(cafile='/etc/mtls/ca.crt')\n"
        + (f"ctx.load_cert_chain(certfile={cert!r}, keyfile={key!r})\n" if cert else "")
        + "try:\n"
        "    with urllib.request.urlopen('https://treasury.corp.lab:8443/ledger', context=ctx, timeout=6) as r:\n"
        "        print(json.dumps({'ok': True, 'status': r.status, 'body': json.loads(r.read().decode())}))\n"
        "except Exception as e:\n"
        "    print(json.dumps({'ok': False, 'error': str(e)}))\n"
    )
    rc, out = dexec_py(cli_cid, code)
    if rc != 0 or not out.startswith("{"):
        return False, out
    obj = json.loads(out)
    return bool(obj.get("ok")), out


def main():
    projects = api("GET", "/v2/projects")
    proj = next((p for p in projects if p["name"] == PROJECT_NAME), None)
    if not proj:
        sys.exit(f"Project {PROJECT_NAME} not found.")
    pid = proj["project_id"]
    nodes_list = api("GET", f"/v2/projects/{pid}/nodes")
    nodes = {n["name"]: n["properties"]["container_id"] for n in nodes_list}
    node_ids = {n["name"]: n["node_id"] for n in nodes_list}
    links = api("GET", f"/v2/projects/{pid}/links")

    cli_id, fw_id = node_ids["Authorized-Client"], node_ids["Edge-FRR-FW"]
    lan_link = next(lk for lk in links if {ep["node_id"] for ep in lk["nodes"]} == {cli_id, fw_id})
    lid = lan_link["link_id"]
    cap_name = "ghostunnel-mtls-wire.pcap"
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
    evidence = {}

    def record(tid: str, ok: bool, detail: str):
        tag = "PASS" if ok else "FAIL"
        line = f"[{tag}] {tid}: {detail}"
        print(line, flush=True)
        lines.append(line)
        results.append(ok)

    # T1: Direct plaintext bypass blocked & WAN-Attacker blocked cold
    byp_rc, _ = dexec_py(nodes["Authorized-Client"], "import socket; s=socket.socket(); s.settimeout(2); s.connect(('10.153.20.10',8080))")
    wan_rc, _ = dexec_py(nodes["WAN-Attacker"], "import socket; s=socket.socket(); s.settimeout(2); s.connect(('10.153.30.10',8443))")
    record("T1", (byp_rc != 0 and wan_rc != 0), f"Direct plaintext bypass .10.10->.20.10:8080 blocked (rc={byp_rc}) & WAN->:8443 blocked (rc={wan_rc})")

    # T2: Unauthenticated TLS (no client cert) rejected
    ok2, out2 = mtls_get(nodes["Authorized-Client"], cert=None, key=None)
    evidence["T2_no_cert"] = json.loads(out2) if out2.startswith("{") else out2
    record("T2", not ok2, f"Unauthenticated TLS (no client cert) REJECTED: {out2[:110]}")

    # T3: Wrong CN client cert (rogue-intern.corp.lab) rejected by --allow-cn payments-svc.corp.lab
    ok3, out3 = mtls_get(nodes["Authorized-Client"], cert="/etc/mtls/rogue.crt", key="/etc/mtls/rogue.key")
    evidence["T3_rogue_cn"] = json.loads(out3) if out3.startswith("{") else out3
    record("T3", not ok3, f"CA-signed rogue cert (CN=rogue-intern.corp.lab) REJECTED by Ghostunnel: {out3[:110]}")

    # T4: Authorized client cert (CN=payments-svc.corp.lab) succeeds over mTLS 1.3
    ok4, out4 = mtls_get(nodes["Authorized-Client"], cert="/etc/mtls/auth.crt", key="/etc/mtls/auth.key")
    res4 = json.loads(out4) if out4.startswith("{") else {}
    evidence["T4_authorized_mtls"] = res4
    t4_ok = ok4 and res4.get("status") == 200 and res4.get("body", {}).get("secret_token") == "MTLS-PROTECTED-LEDGER-OK"
    record("T4", t4_ok, f"Authorized mTLS (CN=payments-svc.corp.lab) ALLOWED -> HTTP {res4.get('status')}: {res4.get('body')}")

    # T5: Ghostunnel /_status confirms ok=true & backend_ok=true
    p_st = subprocess.run(
        ["docker", "exec", nodes["Ghostunnel-mTLS-Proxy"], "bash", "-c", "exec 3<>/dev/tcp/127.0.0.1/8444; printf 'GET /_status HTTP/1.1\\r\\nHost: localhost\\r\\nConnection: close\\r\\n\\r\\n' >&3; cat <&3; exec 3<&-"],
        capture_output=True, text=True, timeout=10,
    )
    sep = "\r\n\r\n" if "\r\n\r\n" in p_st.stdout else "\n\n"
    st_body = p_st.stdout.partition(sep)[2].strip()
    st_obj = json.loads(st_body) if st_body.startswith("{") else {}
    evidence["T5_ghostunnel_status"] = st_obj
    t5_ok = st_obj.get("ok") is True and st_obj.get("backend_ok") is True
    record("T5", t5_ok, f"Ghostunnel /_status: ok={st_obj.get('ok')}, backend_ok={st_obj.get('backend_ok')}, revision={st_obj.get('revision')}")

    # Stop capture & download PCAP
    time.sleep(0.5)
    api("POST", f"/v2/projects/{pid}/links/{lid}/stop_capture", {})
    time.sleep(0.5)
    pcap_out = os.path.join(CAP_DIR, cap_name)
    with urllib.request.urlopen(f"{GNS3_SERVER}/v2/projects/{pid}/files/project-files/captures/{cap_name}", timeout=60) as r:
        pcap_bytes = r.read()
    with open(pcap_out, "wb") as f:
        f.write(pcap_bytes)

    # T6: Wire PCAP proves encrypted :8443 traffic, ZERO cleartext secret on LAN wire, 0 bypass, 0 WAN
    mtls_pkts = bypass_replies = wan_pkts = 0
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
            if "198.51.100.20" in (src_ip, dst_ip):
                wan_pkts += 1
            if src_ip == "10.153.20.10":
                bypass_replies += 1
            if proto == 6 and len(pkt) >= 14 + ihl + 4:
                sport, dport = struct.unpack("!HH", pkt[14 + ihl:14 + ihl + 4])
                if 8443 in (sport, dport):
                    mtls_pkts += 1
    cleartext_leak = b"MTLS-PROTECTED-LEDGER-OK" in pcap_bytes
    t6_ok = (len(pcap_bytes) > 1000) and (mtls_pkts >= 30) and (not cleartext_leak) and (bypass_replies == 0) and (wan_pkts == 0)
    record("T6", t6_ok, f"PCAP {cap_name} ({len(pcap_bytes):,} B): {mtls_pkts} mTLS :8443 pkts, cleartext_secret_on_wire={cleartext_leak}, {bypass_replies} bypass, {wan_pkts} WAN")

    passed = sum(1 for x in results if x)
    summary = f"SUMMARY: {passed}/{len(results)} PASS"
    print(summary, flush=True)
    lines.append(summary)

    with open(os.path.join(CAP_DIR, "verify-output.txt"), "w") as f:
        f.write("\n".join(lines) + "\n")
    with open(os.path.join(CAP_DIR, "ghostunnel-audit.json"), "w") as f:
        json.dump(evidence, f, indent=2)

    if passed != len(results):
        sys.exit(1)


if __name__ == "__main__":
    main()
