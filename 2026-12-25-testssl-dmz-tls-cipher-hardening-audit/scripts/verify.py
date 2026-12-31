#!/usr/bin/env python3
import os, sys, json, time, subprocess, urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-testssl-dmz-tls-cipher-hardening-audit"
BASE_DIR = Path(__file__).resolve().parent.parent
CAP_DIR = BASE_DIR / "captures"
CAP_DIR.mkdir(exist_ok=True)

def api(method, path):
    with urllib.request.urlopen(f"{GNS3_SERVER}/v2{path}", timeout=30) as r:
        return json.loads(r.read())

def run_in(cid, cmd):
    return subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)

def run_testssl(aud_cid, out_file):
    cmd = f"rm -f {out_file} && bash /opt/testssl/testssl.sh --openssl /usr/bin/openssl --protocols --headers --quiet --color 0 --warnings off --connect-timeout 3 --openssl-timeout 3 --jsonfile-pretty {out_file} 172.16.129.20:8443 >/dev/null 2>&1 || true; cat {out_file}"
    r = run_in(aud_cid, cmd)
    return json.loads(r.stdout)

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

    run_in(cids["Edge-FRR-FW"], "pkill -9 tcpdump 2>/dev/null || true; rm -f /tmp/tls-dmz.pcap")
    subprocess.run(["docker", "exec", "-d", cids["Edge-FRR-FW"], "tcpdump", "-U", "--immediate-mode", "-i", "eth1", "-s", "0", "-w", "/tmp/tls-dmz.pcap", "tcp", "port", "8443"], check=True)
    time.sleep(1)

    # T1: Edge-FRR-FW blocks WAN-Client access to DMZ admin port :9443
    r1 = run_in(cids["WAN-Client"], "python3 -c \"import urllib.request; urllib.request.urlopen('http://172.16.129.20:9443/', timeout=2)\"")
    fw_out = run_in(cids["Edge-FRR-FW"], "$(command -v iptables-nft || command -v iptables) -L FORWARD -v -n -x").stdout
    wan_drops = 0
    for ln in fw_out.splitlines():
        if "eth2" in ln and "198.51.100.0/24" in ln and "DROP" in ln:
            wan_drops = int(ln.split()[0])
    record("T1_EDGE_FW_BLOCKS_WAN_ADMIN_PORT_9443", r1.returncode != 0 and wan_drops > 0, f"wan_rc={r1.returncode}, drop_pkts={wan_drops}")

    # T2: Baseline testssl.sh audit in LEGACY mode catches TLS 1.2 only, no TLS 1.3, missing HSTS
    run_in(cids["SecOps-TLS-Auditor"], "python3 -c \"import urllib.request,json; urllib.request.urlopen(urllib.request.Request('http://172.16.129.20:9443/reload', data=json.dumps({'profile':'legacy'}).encode(), method='POST'))\"")
    time.sleep(0.5)
    leg = run_testssl(cids["SecOps-TLS-Auditor"], "/tmp/legacy.json")
    (CAP_DIR / "testssl-legacy-audit.json").write_text(json.dumps(leg, indent=2) + "\n")
    leg_res = next(r for r in leg.get("scanResult", []) if "protocols" in r)
    leg_map = {x["id"]: x["finding"] for x in leg_res.get("protocols", [])}
    leg_hdr = {x["id"]: x["finding"] for x in leg_res.get("headerResponse", [])}
    t2_ok = ("offered" in leg_map.get("TLS1_2", "").lower() and "not offered" in leg_map.get("TLS1_3", "").lower())
    record("T2_TESTSSL_BASELINE_CATCHES_LEGACY_TLS12_AND_NO_TLS13", t2_ok, f"TLS1_2={leg_map.get('TLS1_2')!r}, TLS1_3={leg_map.get('TLS1_3')!r}, HSTS={leg_hdr.get('HSTS')!r}")

    # Switch DMZ-Web-Gateway to HARDENED TLS 1.3 ONLY + HSTS
    run_in(cids["SecOps-TLS-Auditor"], "python3 -c \"import urllib.request,json; urllib.request.urlopen(urllib.request.Request('http://172.16.129.20:9443/reload', data=json.dumps({'profile':'hardened'}).encode(), method='POST'))\"")
    time.sleep(0.5)

    # T3: Post-hardening testssl.sh audit proves TLS 1.3 ONLY & HSTS present
    hrd = run_testssl(cids["SecOps-TLS-Auditor"], "/tmp/hardened.json")
    (CAP_DIR / "testssl-hardened-audit.json").write_text(json.dumps(hrd, indent=2) + "\n")
    hrd_res = next(r for r in hrd.get("scanResult", []) if "protocols" in r)
    hrd_map = {x["id"]: x["finding"] for x in hrd_res.get("protocols", [])}
    hrd_hdr = {x["id"]: x["finding"] for x in hrd_res.get("headerResponse", [])}
    hsts_val = hrd_hdr.get("HSTS_time") or hrd_hdr.get("HSTS") or ""
    t3_ok = ("not offered" in hrd_map.get("TLS1_2", "").lower() and "offered" in hrd_map.get("TLS1_3", "").lower() and "63072000" in hsts_val)
    record("T3_TESTSSL_VERIFIES_HARDENED_TLS13_ONLY_AND_HSTS", t3_ok, f"TLS1_2={hrd_map.get('TLS1_2')!r}, TLS1_3={hrd_map.get('TLS1_3')!r}, HSTS={hsts_val!r}")

    # T4: WAN-Client TLS 1.2 downgrade attempt is REJECTED by hardened DMZ Gateway
    t4_py = (
        "import ssl, socket\n"
        "ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)\n"
        "ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE\n"
        "ctx.minimum_version = ssl.TLSVersion.TLSv1_2; ctx.maximum_version = ssl.TLSVersion.TLSv1_2\n"
        "try:\n"
        "  with ctx.wrap_socket(socket.create_connection(('172.16.129.20', 8443), timeout=3)) as s:\n"
        "    print('UNEXPECTED_OK')\n"
        "except Exception as e:\n"
        "  print('REJECTED:' + type(e).__name__)\n"
    )
    r4 = subprocess.run(["docker", "exec", "-i", cids["WAN-Client"], "python3", "-"], input=t4_py, capture_output=True, text=True)
    record("T4_WAN_TLS12_DOWNGRADE_REJECTED", r4.stdout.strip().startswith("REJECTED:"), f"result={r4.stdout.strip()}")

    # T5: WAN-Client TLS 1.3 connection succeeds with HSTS header
    t5_py = (
        "import ssl, urllib.request, json\n"
        "ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)\n"
        "ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE\n"
        "ctx.minimum_version = ssl.TLSVersion.TLSv1_3\n"
        "with urllib.request.urlopen('https://172.16.129.20:8443/', context=ctx, timeout=5) as r:\n"
        "  print(json.dumps({'status': r.status, 'hsts': r.headers.get('Strict-Transport-Security'), 'body': json.loads(r.read().decode())}))\n"
    )
    r5 = subprocess.run(["docker", "exec", "-i", cids["WAN-Client"], "python3", "-"], input=t5_py, capture_output=True, text=True)
    j5 = json.loads(r5.stdout.strip())
    record("T5_WAN_TLS13_HTTPS_SUCCEEDS_WITH_HSTS", j5["status"] == 200 and "63072000" in (j5.get("hsts") or ""), f"status={j5['status']}, profile={j5['body'].get('profile')}, hsts={j5.get('hsts')!r}")

    # T6: PCAP proves SecOps audit & WAN TLS handshakes captured on DMZ :8443
    time.sleep(1)
    run_in(cids["Edge-FRR-FW"], "pkill -INT tcpdump || true")
    time.sleep(1)
    pcap_local = CAP_DIR / "testssl-dmz-tls.pcap"
    subprocess.run(["docker", "cp", f"{cids['Edge-FRR-FW']}:/tmp/tls-dmz.pcap", str(pcap_local)], check=True)
    pcap_bytes = pcap_local.stat().st_size if pcap_local.exists() else 0
    tcp_sum = run_in(cids["Edge-FRR-FW"], "tcpdump -nn -r /tmp/tls-dmz.pcap 2>/dev/null || true").stdout
    aud_pkts = sum(1 for ln in tcp_sum.splitlines() if "10.129.10.10" in ln)
    wan_pkts = sum(1 for ln in tcp_sum.splitlines() if "198.51.100.20" in ln)
    record("T6_DMZ_TLS_PCAP_AUDITOR_AND_WAN_VERIFIED", pcap_bytes > 5000 and aud_pkts >= 40 and wan_pkts >= 10, f"pcap_bytes={pcap_bytes}, aud_pkts={aud_pkts}, wan_pkts={wan_pkts}")

    passed = sum(1 for ok, _ in results if ok)
    summary = f"SUMMARY: {passed}/{len(results)} PASS"
    print(summary)
    (CAP_DIR / "verify-output.txt").write_text("\n".join(line for _, line in results) + "\n" + summary + "\n")
    sys.exit(0 if passed == len(results) else 1)

if __name__ == "__main__":
    main()
