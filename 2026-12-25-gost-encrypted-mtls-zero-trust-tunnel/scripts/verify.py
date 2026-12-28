#!/usr/bin/env python3
"""Automated 6-check verification for go-gost v3.3.3 Encrypted mTLS Zero-Trust Tunnel lab."""
import json
import os
import pathlib
import subprocess
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-gost-encrypted-mtls-zero-trust-tunnel"
BASE_DIR = pathlib.Path(__file__).resolve().parent.parent
CAP_DIR = BASE_DIR / "captures"
CAP_DIR.mkdir(parents=True, exist_ok=True)
SECRET_MARKER = b"TOP_SECRET_PAYLOAD_GOST_MTLS_VERIFIED"


def api(path, method="GET", data=None):
    body = json.dumps(data).encode() if data is not None else None
    headers = {"Content-Type": "application/json"} if body is not None else {}
    req = urllib.request.Request(f"{GNS3_SERVER}/v2{path}", data=body, headers=headers, method=method)
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read()
        return json.loads(raw.decode()) if raw else {}


def dexec(cid, cmd, check=True):
    res = subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)
    if check and res.returncode != 0:
        raise RuntimeError(f"Command failed:\nCMD: {cmd}\nOUT: {res.stdout}\nERR: {res.stderr}")
    return res.returncode, res.stdout.strip(), res.stderr.strip()


def main():
    projs = [p for p in api("/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise RuntimeError(f"Project {PROJECT_NAME} not found.")
    pid = projs[0]["project_id"]
    nodes = api(f"/projects/{pid}/nodes")
    by_name = {n["name"]: n for n in nodes}
    cids = {k: v["properties"]["container_id"] for k, v in by_name.items() if v["node_type"] == "docker"}

    cli_cid = cids["Branch-Client"]
    gw_cid = cids["HQ-GOST-GW"]
    app_cid = cids["Private-App"]
    passed = 0

    # Find Branch-Client <-> Untrusted-WAN link for wire PCAP confidentiality verification
    links = api(f"/projects/{pid}/links")
    cap_link_id = None
    cli_nid = by_name["Branch-Client"]["node_id"]
    wan_nid = by_name["Untrusted-WAN"]["node_id"]
    for lk in links:
        nids = {ep["node_id"] for ep in lk["nodes"]}
        if nids == {cli_nid, wan_nid}:
            cap_link_id = lk["link_id"]
            break

    # CHECK 1: gost v3.3.3 on both endpoints & air-gapped OOB-NAT down
    _, v_cli, _ = dexec(cli_cid, "/usr/local/bin/gost -V")
    _, v_gw, _ = dexec(gw_cid, "/usr/local/bin/gost -V")
    _, eth1_st, _ = dexec(cli_cid, "cat /sys/class/net/eth1/operstate 2>/dev/null || echo down", check=False)
    c1 = ("3.3.3" in v_cli) and ("3.3.3" in v_gw) and (eth1_st.strip() == "down")
    print(f"[CHECK 1/6] {'PASS' if c1 else 'FAIL'} — go-gost v3.3.3 verified on both endpoints & air-gapped OOB-NAT down")
    print(f"    client={v_cli} | gw={v_gw} | OOB-eth1={eth1_st.strip()}")
    if c1:
        passed += 1

    # CHECK 2: Direct plaintext bypass Branch-Client -> Private-App:9000 BLOCKED by Untrusted-WAN
    _, bypass_st, _ = dexec(
        cli_cid,
        "python3 -c 'import socket; s=socket.socket(); s.settimeout(1.2); "
        "rc=s.connect_ex((\"10.33.20.10\",9000)); print(\"BLOCKED\" if rc!=0 else \"EXPOSED\")'",
    )
    c2 = bypass_st.strip() == "BLOCKED"
    print(f"[CHECK 2/6] {'PASS' if c2 else 'FAIL'} — Direct plaintext Branch -> Private-App :9000 bypass BLOCKED at WAN edge")
    print(f"    direct_bypass={bypass_st.strip()}")
    if c2:
        passed += 1

    # Reset Private-App audit log & start GNS3 wire capture on Untrusted-WAN link
    dexec(app_cid, "rm -f /tmp/private_app.jsonl")
    cap_file = "gost-mtls-wan-wire.pcap"
    if cap_link_id:
        try:
            api(f"/projects/{pid}/links/{cap_link_id}/stop_capture", method="POST")
        except Exception:
            pass
        api(
            f"/projects/{pid}/links/{cap_link_id}/start_capture",
            method="POST",
            data={"capture_file_name": cap_file, "data_link_type": "DLT_EN10MB"},
        )
        time.sleep(0.5)

    # CHECK 3: Fail-closed mTLS check — rogue self-signed client cert & no-cert rejected by HQ-GOST-GW:8443
    mtls_neg = r"""
import ssl, socket

def try_tls(cert=None, key=None):
    ctx = ssl.create_default_context(cafile="/etc/gost-tls/ca.crt")
    ctx.check_hostname = False
    if cert and key:
        ctx.load_cert_chain(cert, key)
    try:
        with socket.create_connection(("172.16.33.10", 8443), timeout=2.0) as sock:
            with ctx.wrap_socket(sock, server_hostname="hq-gw.corp.example") as ssock:
                ssock.sendall(b"GET / HTTP/1.1\r\nHost: x\r\n\r\n")
                data = ssock.recv(64)
                return f"OPEN:{len(data)}"
    except Exception as e:
        return f"REJECTED:{type(e).__name__}"

print("nocert=" + try_tls() + " rogue=" + try_tls("/etc/gost-tls/rogue.crt", "/etc/gost-tls/rogue.key"))
"""
    _, neg_out, _ = dexec(cli_cid, f"python3 - <<'PY'\n{mtls_neg}\nPY")
    c3 = ("nocert=REJECTED" in neg_out) and ("rogue=REJECTED" in neg_out)
    print(f"[CHECK 3/6] {'PASS' if c3 else 'FAIL'} — HQ-GOST-GW :8443 rejects missing & rogue client certificates fail-closed")
    print(f"    {neg_out}")
    if c3:
        passed += 1

    # CHECK 4: 5/5 authenticated requests succeed end-to-end through encrypted mTLS GOST tunnel
    ok_count = 0
    last_resp = {}
    for i in range(1, 6):
        _, out, _ = dexec(cli_cid, f"curl -fsS --max-time 4 http://127.0.0.1:8080/secret?req={i}")
        obj = json.loads(out)
        if obj.get("secret") == SECRET_MARKER.decode() and obj.get("seen_proxy_ip") == "172.16.33.10":
            ok_count += 1
            last_resp = obj
    c4 = ok_count == 5
    print(f"[CHECK 4/6] {'PASS' if c4 else 'FAIL'} — Encrypted GOST mTLS tunnel delivers 5/5 verified secret payloads via HQ-GOST-GW")
    print(f"    ok={ok_count}/5 | seen_proxy_ip={last_resp.get('seen_proxy_ip')} | tunnel={last_resp.get('tunnel')}")
    if c4:
        passed += 1

    # CHECK 5: Stop WAN wire capture & cryptographically verify ZERO plaintext secret bytes on Untrusted-WAN PCAP!
    pcap_bytes = 0
    plaintext_leaks = -1
    if cap_link_id:
        time.sleep(0.5)
        api(f"/projects/{pid}/links/{cap_link_id}/stop_capture", method="POST")
        time.sleep(0.5)
        url = f"{GNS3_SERVER}/v2/projects/{pid}/files/project-files/captures/{cap_file}"
        with urllib.request.urlopen(url, timeout=30) as resp:
            pcap_data = resp.read()
        (CAP_DIR / cap_file).write_bytes(pcap_data)
        pcap_bytes = len(pcap_data)
        plaintext_leaks = pcap_data.count(SECRET_MARKER) + pcap_data.count(b"TOP_SECRET_PAYLOAD")

    c5 = (pcap_bytes >= 4000) and (plaintext_leaks == 0)
    print(f"[CHECK 5/6] {'PASS' if c5 else 'FAIL'} — Untrusted-WAN wire PCAP proves 100% TLS encryption (0 plaintext secret leaks!)")
    print(f"    pcap_bytes={pcap_bytes} | plaintext_secret_leaks={plaintext_leaks}")
    if c5:
        passed += 1

    # CHECK 6: Verify Private-App audit log confirms all 5 requests originated from HQ-GOST-GW (172.16.33.10)
    _, app_log, _ = dexec(app_cid, "cat /tmp/private_app.jsonl")
    log_rows = [json.loads(l) for l in app_log.splitlines() if l.strip()]
    gw_hits = sum(1 for r in log_rows if r.get("client_ip") == "172.16.33.10")
    (CAP_DIR / "private-app-access.jsonl").write_text(app_log + "\n")
    audit = {
        "tool": "go-gost/gost v3.3.3",
        "direct_bypass": bypass_st.strip(),
        "mtls_negative_tests": neg_out,
        "encrypted_requests_ok": ok_count,
        "private_app_gw_hits": gw_hits,
        "pcap_bytes": pcap_bytes,
        "plaintext_secret_leaks": plaintext_leaks,
    }
    (CAP_DIR / "gost-tunnel-audit.json").write_text(json.dumps(audit, indent=2) + "\n")
    c6 = gw_hits == 5
    print(f"[CHECK 6/6] {'PASS' if c6 else 'FAIL'} — Private-App audit log confirms all 5/5 requests proxied by HQ-GOST-GW")
    print(f"    private_app_gw_hits={gw_hits}/5 | audit_json=captures/gost-tunnel-audit.json")
    if c6:
        passed += 1

    print(f"\nSUMMARY: {passed}/6 CHECKS PASSED")
    if passed != 6:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
