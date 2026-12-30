#!/usr/bin/env python3
import base64, os, sys, json, time, subprocess, urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-openbao-dynamic-pki-transit-secrets-gateway"
BASE_DIR = Path(__file__).resolve().parent.parent
CAP_DIR = BASE_DIR / "captures"
CAP_DIR.mkdir(exist_ok=True)

def api(method, path):
    with urllib.request.urlopen(f"{GNS3_SERVER}/v2{path}", timeout=30) as r:
        return json.loads(r.read())

def run_in(cid, cmd):
    return subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)

def bao_req(app_cid, method, path, payload=None, token="netops-workload-token"):
    py = (
        "import json, urllib.request, urllib.error\n"
        f"data = {json.dumps(json.dumps(payload).encode().decode())}.encode() if {payload is not None} else None\n"
        f"req = urllib.request.Request('http://172.16.132.10:8200/v1/{path}', data=data, "
        f"headers={{'X-Vault-Token': '{token}', 'Content-Type': 'application/json'}}, method='{method}')\n"
        "try:\n"
        "  with urllib.request.urlopen(req, timeout=10) as r:\n"
        "    print(json.dumps({'status': r.status, 'body': json.loads(r.read().decode())}))\n"
        "except urllib.error.HTTPError as e:\n"
        "  print(json.dumps({'status': e.code, 'body': json.loads(e.read().decode())}))\n"
    )
    r = subprocess.run(["docker", "exec", "-i", app_cid, "python3", "-"], input=py, capture_output=True, text=True)
    return json.loads(r.stdout.strip())

def main():
    projs = api("GET", "/projects")
    pid = next(p["project_id"] for p in projs if p["name"] == PROJECT_NAME)
    nodes = api("GET", f"/projects/{pid}/nodes")
    cids = {n["name"]: n["properties"]["container_id"] for n in nodes if n.get("properties", {}).get("container_id")}

    results = []
    def record(name, ok, detail):
        tag = "PASS" if ok else "FAIL"
        line = f"[{tag}] {name}: {detail}"
        print(line)
        results.append((ok, line))

    run_in(cids["Edge-FRR-FW"], "pkill -9 tcpdump 2>/dev/null || true; rm -f /tmp/bao-dmz.pcap")
    subprocess.run(["docker", "exec", "-d", cids["Edge-FRR-FW"], "tcpdump", "-U", "--immediate-mode", "-i", "eth1", "-s", "0", "-w", "/tmp/bao-dmz.pcap", "tcp", "port", "8200"], check=True)
    time.sleep(1)

    # T1: Edge-FRR-FW blocks WAN-Attacker probing OpenBao :8200
    r1 = run_in(cids["WAN-Attacker"], "python3 -c \"import urllib.request; urllib.request.urlopen('http://172.16.132.10:8200/v1/sys/health', timeout=2)\"")
    fw_out = run_in(cids["Edge-FRR-FW"], "$(command -v iptables-nft || command -v iptables) -L FORWARD -v -n -x").stdout
    wan_drops = 0
    for ln in fw_out.splitlines():
        if "eth2" in ln and "198.51.100.0/24" in ln and "DROP" in ln:
            wan_drops = int(ln.split()[0])
    record("T1_EDGE_FW_BLOCKS_WAN_PROBE_TO_OPENBAO", r1.returncode != 0 and wan_drops > 0, f"wan_rc={r1.returncode}, drop_pkts={wan_drops}")

    # T2: App-Workload mints short-lived dynamic X.509 cert via PKI engine
    r2 = bao_req(cids["App-Workload"], "POST", "pki/issue/netops-role", {"common_name": "r1-edge.corp.internal", "ttl": "15m"})
    cert_data = r2.get("body", {}).get("data", {})
    (CAP_DIR / "openbao-pki-cert-meta.json").write_text(json.dumps({"status": r2["status"], "serial_number": cert_data.get("serial_number"), "expiration": cert_data.get("expiration"), "has_pem_cert": "BEGIN CERTIFICATE" in cert_data.get("certificate", "")}, indent=2) + "\n")
    t2_ok = r2["status"] == 200 and "BEGIN CERTIFICATE" in cert_data.get("certificate", "") and bool(cert_data.get("serial_number"))
    record("T2_OPENBAO_MINTS_DYNAMIC_X509_CERT", t2_ok, f"http={r2['status']}, serial={cert_data.get('serial_number')}")

    # T3: Transit Encryption-as-a-Service encrypt & round-trip decrypt BGP secret
    secret_plain = "BGP_MD5_KEY_AS65401_LAB"
    b64_plain = base64.b64encode(secret_plain.encode()).decode()
    r3_enc = bao_req(cids["App-Workload"], "POST", "transit/encrypt/netops-bgp-key", {"plaintext": b64_plain})
    ct = r3_enc.get("body", {}).get("data", {}).get("ciphertext", "")
    r3_dec = bao_req(cids["App-Workload"], "POST", "transit/decrypt/netops-bgp-key", {"ciphertext": ct})
    dec_b64 = r3_dec.get("body", {}).get("data", {}).get("plaintext", "")
    dec_plain = base64.b64decode(dec_b64).decode() if dec_b64 else ""
    (CAP_DIR / "openbao-transit-roundtrip.json").write_text(json.dumps({"ciphertext": ct, "decrypted_match": dec_plain == secret_plain}, indent=2) + "\n")
    record("T3_OPENBAO_TRANSIT_ENCRYPT_DECRYPT_VERIFIED", ct.startswith("vault:v1:") and dec_plain == secret_plain, f"ciphertext_prefix={ct[:18]}..., roundtrip_match={dec_plain == secret_plain}")

    # T4: Least-privilege HCL policy blocks App-Workload reading admin-root-keys (HTTP 403)
    r4 = bao_req(cids["App-Workload"], "GET", "secret/data/admin-root-keys")
    (CAP_DIR / "openbao-acl-deny.json").write_text(json.dumps(r4, indent=2) + "\n")
    record("T4_OPENBAO_HCL_POLICY_DENIES_ADMIN_SECRET", r4["status"] == 403 and "permission denied" in json.dumps(r4["body"]).lower(), f"http={r4['status']}, errors={r4['body'].get('errors')}")

    # T5: Unauthenticated request without token is rejected (HTTP 403)
    r5 = bao_req(cids["App-Workload"], "POST", "pki/issue/netops-role", {"common_name": "rogue.corp.internal"}, token="invalid-token")
    record("T5_OPENBAO_REJECTS_INVALID_TOKEN", r5["status"] == 403, f"http={r5['status']}, errors={r5['body'].get('errors')}")

    # T6: DMZ PCAP proves only App-Workload talked to OpenBao :8200 (zero WAN packets)
    time.sleep(1)
    run_in(cids["Edge-FRR-FW"], "pkill -INT tcpdump || true")
    time.sleep(1)
    pcap_local = CAP_DIR / "openbao-dmz-secrets.pcap"
    subprocess.run(["docker", "cp", f"{cids['Edge-FRR-FW']}:/tmp/bao-dmz.pcap", str(pcap_local)], check=True)
    pcap_bytes = pcap_local.stat().st_size if pcap_local.exists() else 0
    tcp_sum = run_in(cids["Edge-FRR-FW"], "tcpdump -nn -r /tmp/bao-dmz.pcap 2>/dev/null || true").stdout
    app_pkts = sum(1 for ln in tcp_sum.splitlines() if "10.132.10.10" in ln)
    wan_pkts = sum(1 for ln in tcp_sum.splitlines() if "198.51.100.20" in ln)
    record("T6_DMZ_PCAP_APP_WORKLOAD_ONLY_ZERO_WAN", pcap_bytes > 5000 and app_pkts >= 30 and wan_pkts == 0, f"pcap_bytes={pcap_bytes}, app_pkts={app_pkts}, wan_pkts={wan_pkts}")

    passed = sum(1 for ok, _ in results if ok)
    summary = f"SUMMARY: {passed}/{len(results)} PASS"
    print(summary)
    (CAP_DIR / "verify-output.txt").write_text("\n".join(line for _, line in results) + "\n" + summary + "\n")
    sys.exit(0 if passed == len(results) else 1)

if __name__ == "__main__":
    main()
