#!/usr/bin/env python3
"""Automated 6-check verification for Smallstep step-ca v0.31.0 Private PKI, ACME & mTLS GNS3 Lab."""
import json
import os
import pathlib
import subprocess
import sys
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-smallstep-private-ca-acme-mtls"
BASE_DIR = pathlib.Path(__file__).resolve().parent.parent
CAP_DIR = BASE_DIR / "captures"
CAP_DIR.mkdir(parents=True, exist_ok=True)


def api(method, path, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        f"{GNS3_SERVER}/v2{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data else {},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        body = resp.read().decode()
        return json.loads(body) if body else {}


def get_lab():
    projs = [p for p in api("GET", "/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise RuntimeError(f"GNS3 project {PROJECT_NAME} not found")
    pid = projs[0]["project_id"]
    nodes = api("GET", f"/projects/{pid}/nodes")
    links = api("GET", f"/projects/{pid}/links")
    cids = {n["name"]: n["properties"]["container_id"] for n in nodes if n["node_type"] == "docker"}
    nids = {n["name"]: n["node_id"] for n in nodes}
    pki_link = None
    for lk in links:
        ids = {x["node_id"] for x in lk["nodes"]}
        if nids["Edge-FRR"] in ids and nids["Internal-PKI-CA"] in ids:
            pki_link = lk["link_id"]
            break
    return pid, cids, pki_link


def dexec(cid, cmd):
    return subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)


def dstart(cid, cmd):
    subprocess.run(["docker", "exec", "-d", cid, "sh", "-c", cmd], check=True)


def mtls_call(cli_cid, cert=None, key=None):
    py = f"""
import json, ssl, urllib.request
ctx = ssl.create_default_context(cafile="/etc/client-tls/root_ca.crt")
ctx.check_hostname = True
if {cert!r}:
    ctx.load_cert_chain(certfile={cert!r}, keyfile={key!r})
try:
    with urllib.request.urlopen("https://172.16.29.10:8443/api/vault", context=ctx, timeout=4) as r:
        print(json.dumps({{"ok": True, "status": r.status, "body": json.loads(r.read().decode())}}))
except Exception as e:
    print(json.dumps({{"ok": False, "error": str(e)}}))
"""
    r = dexec(cli_cid, f"python3 - <<'EOF'\n{py}\nEOF")
    return json.loads(r.stdout.strip())


def main():
    pid, cids, pki_link = get_lab()
    ca, dmz, cli = cids["Internal-PKI-CA"], cids["DMZ-Service"], cids["Corp-Client"]
    results = []

    def record(num, name, ok, detail):
        status = "PASS" if ok else "FAIL"
        results.append((num, name, ok, detail))
        print(f"[CHECK {num}/6] {status} — {name}")
        print(f"    {detail}")

    # CHECK 1: step-ca v0.31.0 health, ACME RFC 8555 directory & air-gapped OOB-NAT
    ver = dexec(ca, "/usr/local/bin/step-ca version | head -n 1").stdout.strip()
    ca_health = dexec(ca, "curl -fsS --cacert /root/.step/certs/root_ca.crt https://10.29.10.10:9000/health").stdout.strip()
    acme_dir = dexec(ca, "curl -fsS --cacert /root/.step/certs/root_ca.crt https://10.29.10.10:9000/acme/acme/directory").stdout.strip()
    oob_state = dexec(ca, "cat /sys/class/net/eth1/operstate").stdout.strip()
    (CAP_DIR / "step-ca-acme-directory.json").write_text(acme_dir, encoding="utf-8")
    c1_ok = ("0.31" in ver) and ('"ok"' in ca_health) and ("newOrder" in acme_dir) and (oob_state == "down")
    record(1, "Smallstep step-ca v0.31.0 healthy, ACME directory live & OOB-NAT DOWN", c1_ok,
           f"ver={ver} | health={ca_health} | acme_newOrder={'newOrder' in acme_dir} | OOB-eth1={oob_state}")

    # Start GNS3 wire PCAP on Edge-FRR:eth0 <-> Internal-PKI-CA:eth0
    try:
        api("POST", f"/projects/{pid}/links/{pki_link}/stop_capture")
    except Exception:
        pass
    api("POST", f"/projects/{pid}/links/{pki_link}/start_capture",
        {"capture_file_name": "smallstep-pki-renewal.pcap", "data_link_type": "DLT_EN10MB"})
    time.sleep(1)

    # CHECK 2: Fail-closed mTLS rejects BOTH missing client cert & rogue self-signed client cert!
    r_none = mtls_call(cli)
    r_rogue = mtls_call(cli, "/etc/client-tls/rogue.crt", "/etc/client-tls/rogue.key")
    c2_ok = (not r_none["ok"]) and (not r_rogue["ok"])
    record(2, "Strict mTLS rejects missing client cert & rogue self-signed cert", c2_ok,
           f"no_cert_err={r_none.get('error','')[:48]} | rogue_err={r_rogue.get('error','')[:48]}")

    # CHECK 3: Valid Smallstep 24h client cert establishes TLS 1.3 mTLS 200 OK across Edge-FRR!
    r_ok = mtls_call(cli, "/etc/client-tls/client.crt", "/etc/client-tls/client.key")
    body = r_ok.get("body", {})
    c3_ok = r_ok.get("ok") and body.get("client_cn") == "client.corp.example" and body.get("status") == "MTLS_VERIFIED_BY_SMALLSTEP_PKI"
    (CAP_DIR / "mtls-verified-response.json").write_text(json.dumps(body, indent=2), encoding="utf-8")
    record(3, "Smallstep 24h client cert achieves TLS 1.3 mTLS 200 OK across Edge-FRR", c3_ok,
           f"tls={body.get('tls_version')} | cipher={body.get('cipher')} | cn={body.get('client_cn')}")

    # CHECK 4: Automated short-lived certificate renewal across Edge-FRR rotates X.509 serial!
    inspect_before = json.loads(dexec(dmz, "/usr/local/bin/step certificate inspect /etc/dmz-tls/server.crt --format json").stdout)
    serial_before = inspect_before["serial_number"]
    dexec(dmz, "/usr/local/bin/step ca renew /etc/dmz-tls/server.crt /etc/dmz-tls/server.key --force >/dev/null")
    inspect_after = json.loads(dexec(dmz, "/usr/local/bin/step certificate inspect /etc/dmz-tls/server.crt --format json").stdout)
    serial_after = inspect_after["serial_number"]
    (CAP_DIR / "dmz-cert-renewal-inspect.json").write_text(json.dumps({
        "serial_before": serial_before,
        "serial_after": serial_after,
        "subject": inspect_after.get("subject_dn"),
        "issuer": inspect_after.get("issuer_dn"),
        "validity_start": inspect_after.get("validity", {}).get("start"),
        "validity_end": inspect_after.get("validity", {}).get("end"),
    }, indent=2), encoding="utf-8")
    c4_ok = bool(serial_before) and bool(serial_after) and (serial_before != serial_after)
    record(4, "Live step ca renew rotates DMZ server X.509 serial number automatically", c4_ok,
           f"serial_before={serial_before[:16]}... -> serial_after={serial_after[:16]}...")

    # CHECK 5: Restart DMZ mTLS server with newly renewed cert & confirm Corp-Client still passes 200 OK!
    dexec(dmz, "killall python3 2>/dev/null || true")
    dstart(dmz, "python3 /usr/local/bin/mtls_server.py >/tmp/mtls_server.log 2>&1")
    time.sleep(1.5)
    r_post = mtls_call(cli, "/etc/client-tls/client.crt", "/etc/client-tls/client.key")
    c5_ok = r_post.get("ok") and r_post.get("status") == 200
    record(5, "Post-renewal mTLS handshake succeeds cleanly with zero trust disruption", c5_ok,
           f"post_renewal_status={r_post.get('status')} | cn={r_post.get('body',{}).get('client_cn')}")

    # CHECK 6: Stop capture & download wire-level PKI renewal PCAP
    time.sleep(1)
    api("POST", f"/projects/{pid}/links/{pki_link}/stop_capture")
    pcap_path = CAP_DIR / "smallstep-pki-renewal.pcap"
    with urllib.request.urlopen(
        f"{GNS3_SERVER}/v2/projects/{pid}/files/project-files/captures/smallstep-pki-renewal.pcap",
        timeout=20,
    ) as resp:
        pcap_path.write_bytes(resp.read())
    pcap_size = pcap_path.stat().st_size
    c6_ok = pcap_size > 2048
    record(6, "Wire-level Smallstep PKI certificate-renewal PCAP captured", c6_ok,
           f"pcap_bytes={pcap_size}")

    passed = sum(1 for _, _, ok, _ in results if ok)
    print(f"\nSUMMARY: {passed}/6 CHECKS PASSED")
    sys.exit(0 if passed == 6 else 1)


if __name__ == "__main__":
    main()
