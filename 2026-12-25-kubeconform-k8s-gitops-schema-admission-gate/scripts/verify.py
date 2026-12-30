#!/usr/bin/env python3
import os, sys, json, time, subprocess, urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-kubeconform-k8s-gitops-schema-admission-gate"
BASE_DIR = Path(__file__).resolve().parent.parent
CAP_DIR = BASE_DIR / "captures"
CAP_DIR.mkdir(exist_ok=True)

def api(method, path):
    with urllib.request.urlopen(f"{GNS3_SERVER}/v2{path}", timeout=30) as r:
        return json.loads(r.read())

def run_in(cid, cmd):
    return subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)

def submit_yaml(ci_cid, filename):
    py = (
        "import json, urllib.request, urllib.error\n"
        f"content = open('/opt/manifests/{filename}').read()\n"
        "req = urllib.request.Request('http://172.16.125.10:8080/admit',"
        f"data=json.dumps({{'filename': '{filename}', 'content': content}}).encode(),"
        "headers={'Content-Type': 'application/json'}, method='POST')\n"
        "try:\n"
        "  with urllib.request.urlopen(req, timeout=20) as r:\n"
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

    run_in(cids["Edge-FRR-FW"], "pkill -9 tcpdump 2>/dev/null || true; rm -f /tmp/kc-prod.pcap")
    subprocess.run(["docker", "exec", "-d", cids["Edge-FRR-FW"], "tcpdump", "-U", "--immediate-mode", "-i", "eth2", "-s", "0", "-w", "/tmp/kc-prod.pcap", "tcp", "port", "9090"], check=True)
    time.sleep(1)

    # T1: Direct CI -> Prod Cluster bypass dropped
    r1 = run_in(cids["GitOps-CI-Runner"], "python3 -c \"import urllib.request; urllib.request.urlopen('http://172.16.126.20:9090/manifests', timeout=2)\"")
    fw_out = run_in(cids["Edge-FRR-FW"], "$(command -v iptables-nft || command -v iptables) -L FORWARD -v -n -x").stdout
    direct_drops = 0
    for ln in fw_out.splitlines():
        if "10.125.10.0/24" in ln and "172.16.126.0/24" in ln and "DROP" in ln:
            direct_drops = int(ln.split()[0])
    record("T1_EDGE_FW_BLOCKS_DIRECT_GITOPS_TO_CLUSTER_BYPASS", r1.returncode != 0 and direct_drops > 0, f"bypass_rc={r1.returncode}, drop_pkts={direct_drops}")

    # T2: Kubeconform -strict catches unknown NetworkPolicy field typo
    res2 = submit_yaml(cids["GitOps-CI-Runner"], "bad-strict-netpol.yaml")
    (CAP_DIR / "kubeconform-deny-netpol-typo.json").write_text(json.dumps(res2, indent=2) + "\n")
    errs2 = res2.get("body", {}).get("errors", [])
    record("T2_KUBECONFORM_STRICT_CATCHES_NETPOL_SCHEMA_TYPO", res2["status"] == 403 and any("egressRulesTypo" in str(e) for e in errs2), f"http={res2['status']}, errs={errs2}")

    # T3: Kubeconform catches invalid Service port type
    res3 = submit_yaml(cids["GitOps-CI-Runner"], "bad-type-service.yaml")
    (CAP_DIR / "kubeconform-deny-svc-port.json").write_text(json.dumps(res3, indent=2) + "\n")
    errs3 = res3.get("body", {}).get("errors", [])
    record("T3_KUBECONFORM_CATCHES_INVALID_SERVICE_PORT_TYPE", res3["status"] == 403 and any("integer" in str(e).lower() or "port" in str(e).lower() for e in errs3), f"http={res3['status']}, errs={errs3}")

    # T4: Kubeconform approves & promotes valid multi-doc NetworkPolicy + Service
    res4 = submit_yaml(cids["GitOps-CI-Runner"], "valid-netpol-svc.yaml")
    (CAP_DIR / "kubeconform-allow-valid.json").write_text(json.dumps(res4, indent=2) + "\n")
    sum4 = res4.get("body", {}).get("summary", {})
    record("T4_KUBECONFORM_APPROVES_VALID_NETPOL_AND_SERVICE", res4["status"] == 200 and sum4.get("valid") == 2 and sum4.get("invalid") == 0, f"http={res4['status']}, valid={sum4.get('valid')}, invalid={sum4.get('invalid')}")

    # T5: Prod cluster holds ONLY valid-netpol-svc.yaml
    r5 = run_in(cids["Prod-Cluster-API"], "python3 -c \"import urllib.request; print(urllib.request.urlopen('http://172.16.126.20:9090/manifests').read().decode())\"")
    cl = json.loads(r5.stdout.strip())
    names = [m["filename"] for m in cl.get("manifests", [])]
    record("T5_PROD_CLUSTER_HOLDS_ONLY_VALID_MANIFEST", cl.get("count") == 1 and names == ["valid-netpol-svc.yaml"], f"count={cl.get('count')}, manifests={names}")

    # T6: PCAP proves only DMZ gate reached Prod Cluster API
    time.sleep(1)
    run_in(cids["Edge-FRR-FW"], "pkill -INT tcpdump || true")
    time.sleep(1)
    pcap_local = CAP_DIR / "kubeconform-prod-cluster.pcap"
    subprocess.run(["docker", "cp", f"{cids['Edge-FRR-FW']}:/tmp/kc-prod.pcap", str(pcap_local)], check=True)
    pcap_bytes = pcap_local.stat().st_size if pcap_local.exists() else 0
    tcp_sum = run_in(cids["Edge-FRR-FW"], "tcpdump -nn -r /tmp/kc-prod.pcap 2>/dev/null || true").stdout
    dmz_pkts = sum(1 for ln in tcp_sum.splitlines() if "172.16.125.10" in ln)
    ci_pkts = sum(1 for ln in tcp_sum.splitlines() if "10.125.10.10" in ln)
    record("T6_CLUSTER_PCAP_DMZ_GATE_ONLY_ZERO_CI_BYPASS", pcap_bytes > 400 and dmz_pkts >= 6 and ci_pkts == 0, f"pcap_bytes={pcap_bytes}, dmz_pkts={dmz_pkts}, ci_pkts={ci_pkts}")

    passed = sum(1 for ok, _ in results if ok)
    summary = f"SUMMARY: {passed}/{len(results)} PASS"
    print(summary)
    (CAP_DIR / "verify-output.txt").write_text("\n".join(line for _, line in results) + "\n" + summary + "\n")
    sys.exit(0 if passed == len(results) else 1)

if __name__ == "__main__":
    main()
