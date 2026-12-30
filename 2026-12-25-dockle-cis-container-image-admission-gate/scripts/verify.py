#!/usr/bin/env python3
import os, sys, json, time, subprocess, urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-dockle-cis-container-image-admission-gate"
BASE_DIR = Path(__file__).resolve().parent.parent
CAP_DIR = BASE_DIR / "captures"
CAP_DIR.mkdir(exist_ok=True)

def api(method, path):
    with urllib.request.urlopen(f"{GNS3_SERVER}/v2{path}", timeout=30) as r:
        return json.loads(r.read())

def run_in(cid, cmd):
    return subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)

def submit_img(ci_cid, filename):
    py = (
        "import base64, json, urllib.request, urllib.error\n"
        f"b64 = base64.b64encode(open('/opt/images/{filename}', 'rb').read()).decode()\n"
        "req = urllib.request.Request('http://172.16.122.10:8080/admit',"
        f"data=json.dumps({{'filename': '{filename}', 'tar_b64': b64}}).encode(),"
        "headers={'Content-Type': 'application/json'}, method='POST')\n"
        "try:\n"
        "  with urllib.request.urlopen(req, timeout=30) as r:\n"
        "    print(json.dumps({'status': r.status, 'body': json.loads(r.read().decode())}))\n"
        "except urllib.error.HTTPError as e:\n"
        "  print(json.dumps({'status': e.code, 'body': json.loads(e.read().decode())}))\n"
    )
    r = subprocess.run(["docker", "exec", "-i", ci_cid, "python3", "-"], input=py, capture_output=True, text=True)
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

    run_in(cids["Edge-FRR-FW"], "pkill -9 tcpdump 2>/dev/null || true; rm -f /tmp/dockle-prod.pcap")
    subprocess.run(["docker", "exec", "-d", cids["Edge-FRR-FW"], "tcpdump", "-U", "--immediate-mode", "-i", "eth2", "-s", "0", "-w", "/tmp/dockle-prod.pcap", "tcp", "port", "9090"], check=True)
    time.sleep(1)

    # T1: Direct CI -> Prod Registry bypass blocked
    r1 = run_in(cids["Build-CI-Runner"], "python3 -c \"import urllib.request; urllib.request.urlopen('http://172.16.123.20:9090/images', timeout=2)\"")
    fw_out = run_in(cids["Edge-FRR-FW"], "$(command -v iptables-nft || command -v iptables) -L FORWARD -v -n -x").stdout
    direct_drops = 0
    for ln in fw_out.splitlines():
        if "10.122.10.0/24" in ln and "172.16.123.0/24" in ln and "DROP" in ln:
            direct_drops = int(ln.split()[0])
    record("T1_EDGE_FW_BLOCKS_DIRECT_CI_TO_REGISTRY_BYPASS", r1.returncode != 0 and direct_drops > 0, f"bypass_rc={r1.returncode}, drop_pkts={direct_drops}")

    # T2: Dockle blocks image with baked SSH key & AWS secret (FATAL CIS-DI-0010 + WARN CIS-DI-0001)
    res2 = submit_img(cids["Build-CI-Runner"], "critical-secret-app.tar")
    (CAP_DIR / "dockle-deny-secret.json").write_text(json.dumps(res2, indent=2) + "\n")
    codes2 = res2.get("body", {}).get("blocking_codes", [])
    fatals2 = res2.get("body", {}).get("summary", {}).get("fatal", 0)
    record("T2_DOCKLE_BLOCKS_BAKED_SSH_KEY_AND_AWS_SECRET", res2["status"] == 403 and "CIS-DI-0010" in codes2 and fatals2 >= 1, f"http={res2['status']}, fatal={fatals2}, codes={codes2}")

    # T3: Dockle blocks root-user image (WARN CIS-DI-0001)
    res3 = submit_img(cids["Build-CI-Runner"], "root-nohealth-app.tar")
    (CAP_DIR / "dockle-deny-root.json").write_text(json.dumps(res3, indent=2) + "\n")
    codes3 = res3.get("body", {}).get("blocking_codes", [])
    record("T3_DOCKLE_BLOCKS_ROOT_USER_IMAGE", res3["status"] == 403 and "CIS-DI-0001" in codes3, f"http={res3['status']}, codes={codes3}")

    # T4: Dockle approves & promotes hardened non-root image with HEALTHCHECK
    res4 = submit_img(cids["Build-CI-Runner"], "hardened-netops-app.tar")
    (CAP_DIR / "dockle-allow-hardened.json").write_text(json.dumps(res4, indent=2) + "\n")
    sum4 = res4.get("body", {}).get("summary", {})
    record("T4_DOCKLE_APPROVES_HARDENED_NONROOT_IMAGE", res4["status"] == 200 and sum4.get("fatal") == 0 and sum4.get("warn") == 0, f"http={res4['status']}, pass={sum4.get('pass')}, fatal={sum4.get('fatal')}, warn={sum4.get('warn')}")

    # T5: Prod registry contains ONLY hardened-netops-app.tar
    r5 = run_in(cids["Prod-Image-Registry"], "python3 -c \"import urllib.request; print(urllib.request.urlopen('http://172.16.123.20:9090/images').read().decode())\"")
    reg = json.loads(r5.stdout.strip())
    names = [x["filename"] for x in reg.get("images", [])]
    record("T5_PROD_REGISTRY_HOLDS_ONLY_HARDENED_IMAGE", reg.get("count") == 1 and names == ["hardened-netops-app.tar"], f"count={reg.get('count')}, images={names}")

    # T6: PCAP proves only DMZ gate reached Prod registry
    time.sleep(1)
    run_in(cids["Edge-FRR-FW"], "pkill -INT tcpdump || true")
    time.sleep(1)
    pcap_local = CAP_DIR / "dockle-prod-registry.pcap"
    subprocess.run(["docker", "cp", f"{cids['Edge-FRR-FW']}:/tmp/dockle-prod.pcap", str(pcap_local)], check=True)
    pcap_bytes = pcap_local.stat().st_size if pcap_local.exists() else 0
    tcp_sum = run_in(cids["Edge-FRR-FW"], "tcpdump -nn -r /tmp/dockle-prod.pcap 2>/dev/null || true").stdout
    dmz_pkts = sum(1 for ln in tcp_sum.splitlines() if "172.16.122.10" in ln)
    ci_pkts = sum(1 for ln in tcp_sum.splitlines() if "10.122.10.10" in ln)
    record("T6_PROD_PCAP_DMZ_GATE_ONLY_ZERO_CI_BYPASS", pcap_bytes > 400 and dmz_pkts >= 6 and ci_pkts == 0, f"pcap_bytes={pcap_bytes}, dmz_pkts={dmz_pkts}, ci_pkts={ci_pkts}")

    passed = sum(1 for ok, _ in results if ok)
    summary = f"SUMMARY: {passed}/{len(results)} PASS"
    print(summary)
    (CAP_DIR / "verify-output.txt").write_text("\n".join(line for _, line in results) + "\n" + summary + "\n")
    sys.exit(0 if passed == len(results) else 1)

if __name__ == "__main__":
    main()
