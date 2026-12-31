#!/usr/bin/env python3
import os
import re
import json
import time
import subprocess
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-aerleon-multivendor-yaml-firewall-acl-automation"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CAP_DIR = os.path.join(ROOT, "captures")
os.makedirs(CAP_DIR, exist_ok=True)


def api(method, path, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(f"{GNS3_SERVER}/v2{path}", data=data, method=method)
    if data is not None:
        req.add_header("Content-Type", "application/json")
    with urllib.request.urlopen(req, timeout=30) as r:
        raw = r.read()
        return json.loads(raw) if raw else {}


def dexec_sh(cid, cmd):
    p = subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)
    return p.returncode, p.stdout.strip(), p.stderr.strip()


def dexec_py(cid, script):
    p = subprocess.run(["docker", "exec", "-i", cid, "python3", "-"], input=script, capture_output=True, text=True)
    return p.returncode, p.stdout.strip(), p.stderr.strip()


def probe_ports(cid, host, ports):
    script = f"""
import socket, json
out = {{}}
for p in {ports}:
    s = socket.socket(); s.settimeout(1.5)
    try:
        s.connect(({json.dumps(host)}, p))
        banner = s.recv(64).decode(errors="ignore").strip()
        out[str(p)] = banner or "OPEN"
    except Exception:
        out[str(p)] = "BLOCKED"
    finally:
        s.close()
print(json.dumps(out))
"""
    rc, out, err = dexec_py(cid, script)
    assert rc == 0, f"probe_ports error: {err}"
    return json.loads(out)


def compile_and_push(netops_cid, pol_name):
    rc, _, err = dexec_sh(
        netops_cid,
        f"rm -rf /etc/aerleon/out/* && PYTHONPATH=/opt/aerleon-py python3 -m aerleon.aclgen "
        f"--base_directory /etc/aerleon/pol --definitions_directory /etc/aerleon/def "
        f"--policy_file /etc/aerleon/pol/{pol_name}.yaml --output_directory /etc/aerleon/out",
    )
    assert rc == 0, f"aclgen failed: {err}"
    _, ipt, _ = dexec_sh(netops_cid, f"cat /etc/aerleon/out/{pol_name}")
    _, acl, _ = dexec_sh(netops_cid, f"cat /etc/aerleon/out/{pol_name}.acl")
    _, nft, _ = dexec_sh(netops_cid, f"cat /etc/aerleon/out/{pol_name}.nft")

    # Push compiled iptables artifact over management link to Edge-FRR-FW:9000/apply
    push_rc, push_out, push_err = dexec_py(netops_cid, f"""
import json, urllib.request
ipt = open("/etc/aerleon/out/{pol_name}").read()
data = json.dumps({{"policy_name": "{pol_name}", "iptables_rules": ipt}}).encode()
req = urllib.request.Request("http://10.138.10.1:9000/apply", data=data, headers={{"Content-Type": "application/json"}})
with urllib.request.urlopen(req, timeout=10) as r:
    print(r.read().decode())
""")
    assert push_rc == 0, f"push failed: {push_err}"
    return ipt, acl, nft, json.loads(push_out)


def main():
    proj = next(p for p in api("GET", "/projects") if p["name"] == PROJECT_NAME)
    pid = proj["project_id"]
    node_objs = api("GET", f"/projects/{pid}/nodes")
    nodes = {n["name"]: n["properties"]["container_id"] for n in node_objs}
    node_ids = {n["name"]: n["node_id"] for n in node_objs}

    # Start GNS3 native link capture on Edge-FRR-FW <-> App-Enclave-Host
    links = api("GET", f"/projects/{pid}/links")
    app_nid = node_ids["App-Enclave-Host"]
    app_link = next(l for l in links if any(ep["node_id"] == app_nid for ep in l["nodes"]))
    lid = app_link["link_id"]
    api("POST", f"/projects/{pid}/links/{lid}/stop_capture", {})
    api("POST", f"/projects/{pid}/links/{lid}/start_capture", {"capture_file_name": "aerleon-app-enclave.pcap", "data_link_type": "DLT_EN10MB"})
    time.sleep(1.0)

    results = []

    def record(name, ok, detail):
        tag = "PASS" if ok else "FAIL"
        line = f"[{tag}] {name}: {detail}"
        print(line)
        results.append((ok, line))

    # T1: Aerleon compiles edge-fw-v1.yaml into 3 vendor outputs (iptables, Cisco IOS, nftables)
    v1_ipt, v1_acl, v1_nft, push1 = compile_and_push(nodes["NetOps-Aerleon"], "edge-fw-v1")
    open(os.path.join(CAP_DIR, "edge-fw-v1.ipt"), "w").write(v1_ipt + "\n")
    open(os.path.join(CAP_DIR, "edge-fw-v1.acl"), "w").write(v1_acl + "\n")
    open(os.path.join(CAP_DIR, "edge-fw-v1.nft"), "w").write(v1_nft + "\n")
    ok_t1 = (
        push1.get("ok") is True
        and "--dport 8080" in v1_ipt
        and "ip access-list extended CORP_EDGE_IN" in v1_acl
        and "table ip filtering_policies" in v1_nft
    )
    record("T1_AERLEON_COMPILES_V1_TO_IPTABLES_CISCO_NFTABLES",
           ok_t1,
           f"push_ok={push1.get('ok')}, ipt_bytes={len(v1_ipt)}, cisco_bytes={len(v1_acl)}, nft_bytes={len(v1_nft)}")

    # T2: v1 live enforcement allows :8080, blocks :8443 and :22 from Corp LAN
    corp_v1 = probe_ports(nodes["NetOps-Aerleon"], "172.16.138.20", [8080, 8443, 22])
    ok_t2 = ("APP-API-8080" in corp_v1["8080"]) and corp_v1["8443"] == "BLOCKED" and corp_v1["22"] == "BLOCKED"
    record("T2_V1_ENFORCES_8080_ONLY_BLOCKS_8443_AND_22",
           ok_t2,
           f"corp_8080='{corp_v1['8080']}', corp_8443={corp_v1['8443']}, corp_22={corp_v1['22']}")

    # T3: WAN-Attacker dropped on ALL ports (:8080, :8443, :22)
    wan_v1 = probe_ports(nodes["WAN-Attacker"], "172.16.138.20", [8080, 8443, 22])
    _, fw_out, _ = dexec_sh(nodes["Edge-FRR-FW"], "$(command -v iptables-nft || command -v iptables) -L F_deny-wan-to-app -vnx")
    wan_drops = sum(int(m.group(1)) for m in re.finditer(r"^\s*(\d+)\s+\d+\s+DROP\b", fw_out, re.M))
    ok_t3 = all(v == "BLOCKED" for v in wan_v1.values()) and wan_drops >= 3
    record("T3_WAN_ATTACKER_DROPPED_BY_AERLEON_POLICY",
           ok_t3,
           f"wan_results={wan_v1}, F_deny_wan_drops={wan_drops}")

    # T4: GitOps v2 YAML update compiles & opens :8443 live while keeping :22 and WAN blocked
    v2_ipt, v2_acl, v2_nft, push2 = compile_and_push(nodes["NetOps-Aerleon"], "edge-fw-v2")
    open(os.path.join(CAP_DIR, "edge-fw-v2.ipt"), "w").write(v2_ipt + "\n")
    open(os.path.join(CAP_DIR, "edge-fw-v2.acl"), "w").write(v2_acl + "\n")
    open(os.path.join(CAP_DIR, "edge-fw-v2.nft"), "w").write(v2_nft + "\n")
    corp_v2 = probe_ports(nodes["NetOps-Aerleon"], "172.16.138.20", [8080, 8443, 22])
    wan_v2 = probe_ports(nodes["WAN-Attacker"], "172.16.138.20", [8443])
    ok_t4 = (
        push2.get("ok") is True
        and "APP-API-8080" in corp_v2["8080"]
        and "APP-HTTPS-8443" in corp_v2["8443"]
        and corp_v2["22"] == "BLOCKED"
        and wan_v2["8443"] == "BLOCKED"
    )
    record("T4_GITOPS_V2_RECOMPILES_AND_OPENS_8443_LIVE",
           ok_t4,
           f"corp_8080='{corp_v2['8080']}', corp_8443='{corp_v2['8443']}', corp_22={corp_v2['22']}, wan_8443={wan_v2['8443']}")

    # T5: Multi-vendor parity verified across Cisco IOS (.acl) and nftables (.nft)
    cisco_ok = ("eq 8443" in v2_acl) and ("deny tcp 10.138.10.0 0.0.0.255 172.16.138.0 0.0.0.255 eq 22" in v2_acl)
    nft_ok = ("tcp dport 8443" in v2_nft) and ("tcp dport 22 drop" in v2_nft) and ("198.51.100.0/24" in v2_nft)
    record("T5_CISCO_IOS_AND_NFTABLES_V2_PARITY_VERIFIED",
           cisco_ok and nft_ok,
           f"cisco_ios_parity={cisco_ok}, nftables_parity={nft_ok}")

    # T6: Stop GNS3 link capture and verify App Enclave PCAP (only authorized 8080/8443, 0 SSH, 0 WAN)
    time.sleep(0.5)
    api("POST", f"/projects/{pid}/links/{lid}/stop_capture", {})
    time.sleep(0.5)
    pcap_dst = os.path.join(CAP_DIR, "aerleon-app-enclave.pcap")
    with urllib.request.urlopen(f"{GNS3_SERVER}/v2/projects/{pid}/files/project-files/captures/aerleon-app-enclave.pcap", timeout=30) as r:
        with open(pcap_dst, "wb") as f:
            f.write(r.read())
    pcap_bytes = os.path.getsize(pcap_dst)
    p_ok = subprocess.run(["tcpdump", "-nn", "-r", pcap_dst, "host 10.138.10.10 and (port 8080 or port 8443)"], capture_output=True, text=True)
    p_ssh = subprocess.run(["tcpdump", "-nn", "-r", pcap_dst, "port 22"], capture_output=True, text=True)
    p_wan = subprocess.run(["tcpdump", "-nn", "-r", pcap_dst, "host 198.51.100.20"], capture_output=True, text=True)
    ok_pkts = len([l for l in p_ok.stdout.splitlines() if l.strip()])
    ssh_pkts = len([l for l in p_ssh.stdout.splitlines() if l.strip()])
    wan_pkts = len([l for l in p_wan.stdout.splitlines() if l.strip()])
    record("T6_APP_ENCLAVE_PCAP_AUTHORIZED_ONLY_ZERO_SSH_ZERO_WAN",
           pcap_bytes > 500 and ok_pkts >= 10 and ssh_pkts == 0 and wan_pkts == 0,
           f"pcap_bytes={pcap_bytes}, auth_pkts={ok_pkts}, ssh_22_pkts={ssh_pkts}, wan_pkts={wan_pkts}")

    passed = sum(1 for ok, _ in results if ok)
    summary = f"SUMMARY: {passed}/{len(results)} PASS"
    print(summary)
    with open(os.path.join(CAP_DIR, "verify-output.txt"), "w") as f:
        f.write("\n".join(line for _, line in results) + "\n" + summary + "\n")
    assert passed == len(results), f"Verification failed: {summary}"


if __name__ == "__main__":
    main()
