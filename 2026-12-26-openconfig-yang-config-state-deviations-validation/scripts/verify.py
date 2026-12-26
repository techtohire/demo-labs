#!/usr/bin/env python3
import os
import re
import json
import time
import subprocess
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-openconfig-yang-config-state-deviations-validation"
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


def dexec_sh(cid, cmd, timeout=45):
    p = subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True, timeout=timeout)
    return p.returncode, p.stdout.strip(), p.stderr.strip()


def dexec_py(cid, script):
    p = subprocess.run(["docker", "exec", "-i", cid, "python3", "-"], input=script, capture_output=True, text=True)
    return p.returncode, p.stdout.strip(), p.stderr.strip()


def main():
    proj = next(p for p in api("GET", "/projects") if p["name"] == PROJECT_NAME)
    pid = proj["project_id"]
    node_objs = api("GET", f"/projects/{pid}/nodes")
    nodes = {n["name"]: n["properties"]["container_id"] for n in node_objs if n.get("properties", {}).get("container_id")}
    node_ids = {n["name"]: n["node_id"] for n in node_objs}

    # Start GNS3 native link capture on Edge-FRR-FW <-> Mgmt-Switch (10.140.20.0/24 gNMI plane)
    links = api("GET", f"/projects/{pid}/links")
    fw_id, sw_id = node_ids["Edge-FRR-FW"], node_ids["Mgmt-Switch"]
    mgmt_link = next(l for l in links if {ep["node_id"] for ep in l["nodes"]} == {fw_id, sw_id})
    lid = mgmt_link["link_id"]
    api("POST", f"/projects/{pid}/links/{lid}/stop_capture", {})
    api("POST", f"/projects/{pid}/links/{lid}/start_capture", {"capture_file_name": "openconfig-gnmi-fabric.pcap", "data_link_type": "DLT_EN10MB"})
    time.sleep(1.0)

    results = []

    def record(name, ok, detail):
        tag = "PASS" if ok else "FAIL"
        line = f"[{tag}] {name}: {detail}"
        print(line)
        results.append((ok, line))

    # T1: Edge-FRR-FW drops WAN-Attacker gNMI probes to cEOS1 & cEOS2 (:6030)
    _, out_wan, _ = dexec_py(nodes["WAN-Attacker"], """
import socket, json
res = {}
for name, host, port in [("ceos1_6030", "10.140.20.11", 6030), ("ceos2_6030", "10.140.20.12", 6030)]:
    s = socket.socket(); s.settimeout(2)
    try:
        s.connect((host, port)); res[name] = "OPEN"
    except Exception:
        res[name] = "BLOCKED"
    finally:
        s.close()
print(json.dumps(res))
""")
    wan_res = json.loads(out_wan)
    _, fw_out, _ = dexec_sh(nodes["Edge-FRR-FW"], "$(command -v iptables-nft || command -v iptables) -L FORWARD -vnx")
    drop_pkts = sum(int(m.group(1)) for m in re.finditer(r"^\s*(\d+)\s+\d+\s+DROP\b", fw_out, re.M))
    record("T1_FW_DROPS_WAN_GNMI_PROBES",
           wan_res["ceos1_6030"] == "BLOCKED" and wan_res["ceos2_6030"] == "BLOCKED" and drop_pkts >= 2,
           f"wan_ceos1={wan_res['ceos1_6030']}, wan_ceos2={wan_res['ceos2_6030']}, fw_drop_pkts={drop_pkts}")

    # T2 & T3: pyang config/state tree + deviation diff AND yangson RFC 7951 pre-flight validation
    rc_yv, out_yv, err_yv = dexec_sh(nodes["NetOps-YANG-Controller"], "PYTHONPATH=/opt/oc-venv/site python3 /usr/local/bin/yang-validate.py")
    assert rc_yv == 0, f"yang-validate.py failed: {err_yv}"
    yv = json.loads(out_yv)
    with open(os.path.join(CAP_DIR, "pyang-yangson-validation.json"), "w") as f:
        json.dump(yv, f, indent=2)
    py_ok = (
        yv["pyang"]["base_has_rw_config"]
        and yv["pyang"]["base_has_ro_state"]
        and yv["pyang"]["base_has_loopback_mode"]
        and yv["pyang"]["deviated_config_loopback_removed"]
    )
    record("T2_PYANG_CONFIG_STATE_TREE_AND_VENDOR_DEVIATIONS",
           py_ok,
           f"rw_config={yv['pyang']['base_has_rw_config']}, ro_state={yv['pyang']['base_has_ro_state']}, loopback_removed_by_deviation={yv['pyang']['deviated_config_loopback_removed']}")

    ys = yv["yangson"]
    ys_ok = (
        ys["valid_config"]["valid"] is True
        and ys["readonly_state_write"]["valid"] is False
        and ys["invalid_uint16_mtu"]["valid"] is False
        and ys["unknown_vendor_leaf"]["valid"] is False
    )
    record("T3_YANGSON_PREFLIGHT_SCHEMA_VALIDATION_GATE",
           ys_ok,
           f"valid_ok={ys['valid_config']['valid']}, state_write_rejected={not ys['readonly_state_write']['valid']}, mtu_70000_rejected={not ys['invalid_uint16_mtu']['valid']}, bogus_leaf_rejected={not ys['unknown_vendor_leaf']['valid']}")

    # T4: Live gNMI Capabilities on BOTH Arista-cEOS1 & Arista-cEOS2 (133 OpenConfig models + 43 Arista deviations + 37 augments!)
    rc_c1, out_c1, err_c1 = dexec_sh(
        nodes["NetOps-YANG-Controller"],
        "/usr/local/bin/gnmic -a 10.140.20.11:6030 -u admin -p arista123 --insecure --format json capabilities",
    )
    rc_c2, out_c2, err_c2 = dexec_sh(
        nodes["NetOps-YANG-Controller"],
        "/usr/local/bin/gnmic -a 10.140.20.12:6030 -u admin -p arista123 --insecure --format json capabilities",
    )
    assert rc_c1 == 0, f"cEOS1 capabilities failed: {err_c1}"
    assert rc_c2 == 0, f"cEOS2 capabilities failed: {err_c2}"
    cap1 = json.loads(out_c1)
    cap2 = json.loads(out_c2)
    with open(os.path.join(CAP_DIR, "ceos1-gnmi-capabilities.json"), "w") as f:
        json.dump(cap1, f, indent=2)
    with open(os.path.join(CAP_DIR, "ceos2-gnmi-capabilities.json"), "w") as f:
        json.dump(cap2, f, indent=2)
    mods1 = [m.get("name", "") for m in cap1.get("supported-models", [])]
    oc1 = [m for m in mods1 if m.startswith("openconfig-")]
    devs1 = [m for m in mods1 if "deviation" in m.lower()]
    augs1 = [m for m in mods1 if "arista" in m.lower() and "aug" in m.lower()]
    record("T4_LIVE_GNMI_CAPABILITIES_OPENCONFIG_DEVIATIONS_AND_AUGMENTS",
           len(oc1) >= 100 and len(devs1) >= 30 and len(augs1) >= 20 and len(cap2.get("supported-models", [])) >= 200,
           f"total_models={len(mods1)}, openconfig={len(oc1)}, vendor_deviations={len(devs1)}, vendor_augments={len(augs1)}, ceos2_models={len(cap2.get('supported-models',[]))}")

    # T5: Live OpenConfig config -> state convergence + arista-intf-augments + RO /state Set rejected + eBGP ESTABLISHED on BOTH routers
    desc_val = "OPENCONFIG-YANG-VERIFIED-UPLINK-TO-CEOS2"
    rc_set, err_set = 1, ""
    for _ in range(110):
        rc_set, _, err_set = dexec_sh(
            nodes["NetOps-YANG-Controller"],
            f"/usr/local/bin/gnmic -a 10.140.20.11:6030 -u admin -p arista123 --insecure set "
            f"--update-path '/interfaces/interface[name=Ethernet1]/config/description' --update-value '{desc_val}'",
        )
        if rc_set == 0:
            break
        if "not yet initialized" in err_set:
            time.sleep(3.0)
            continue
        break
    assert rc_set == 0, f"gnmic set description failed: {err_set}"
    time.sleep(1.0)

    rc_get_if, out_get_if, err_get_if = dexec_sh(
        nodes["NetOps-YANG-Controller"],
        "/usr/local/bin/gnmic -a 10.140.20.11:6030 -u admin -p arista123 --insecure --format json get "
        "--path '/interfaces/interface[name=Ethernet1]/config' "
        "--path '/interfaces/interface[name=Ethernet1]/state'",
    )
    assert rc_get_if == 0, f"gnmic get interface failed: {err_get_if}"
    with open(os.path.join(CAP_DIR, "ceos1-openconfig-if-config-state.json"), "w") as f:
        f.write(out_get_if + "\n")

    # Negative live test: attempting gnmic set on read-only /state/oper-status must be rejected by live cEOS!
    rc_ro, _, err_ro = dexec_sh(
        nodes["NetOps-YANG-Controller"],
        "/usr/local/bin/gnmic -a 10.140.20.11:6030 -u admin -p arista123 --insecure set "
        "--update-path '/interfaces/interface[name=Ethernet1]/state/oper-status' --update-value 'DOWN'",
    )

    # Read OpenConfig BGP neighbor operational state from BOTH Arista-cEOS1 and Arista-cEOS2
    rc_bgp1, out_bgp1, _ = dexec_sh(
        nodes["NetOps-YANG-Controller"],
        "/usr/local/bin/gnmic -a 10.140.20.11:6030 -u admin -p arista123 --insecure --format json get "
        "--path '/network-instances/network-instance[name=default]/protocols/protocol[identifier=BGP][name=BGP]/bgp/neighbors/neighbor[neighbor-address=172.16.140.2]/state'",
    )
    rc_bgp2, out_bgp2, _ = dexec_sh(
        nodes["NetOps-YANG-Controller"],
        "/usr/local/bin/gnmic -a 10.140.20.12:6030 -u admin -p arista123 --insecure --format json get "
        "--path '/network-instances/network-instance[name=default]/protocols/protocol[identifier=BGP][name=BGP]/bgp/neighbors/neighbor[neighbor-address=172.16.140.1]/state'",
    )
    with open(os.path.join(CAP_DIR, "ceos1-openconfig-bgp-state.json"), "w") as f:
        f.write(out_bgp1 + "\n")
    with open(os.path.join(CAP_DIR, "ceos2-openconfig-bgp-state.json"), "w") as f:
        f.write(out_bgp2 + "\n")

    state_converged = (out_get_if.count(desc_val) >= 2) and ("arista-intf-augments:" in out_get_if) and ('"UP"' in out_get_if)
    ro_rejected = rc_ro != 0
    bgp_both_estab = (rc_bgp1 == 0) and (rc_bgp2 == 0) and ("ESTABLISHED" in out_bgp1) and ("ESTABLISHED" in out_bgp2)
    record("T5_LIVE_CONFIG_STATE_CONVERGENCE_RO_REJECT_AND_EBGP",
           state_converged and ro_rejected and bgp_both_estab,
           f"config_state_converged={state_converged}, vendor_augment_observed={'arista-intf-augments:' in out_get_if}, ro_state_set_rejected={ro_rejected}, bgp_both_estab={bgp_both_estab}")

    # T6: Stop GNS3 link capture and verify gNMI fabric PCAP (strictly controller <-> cEOS1/cEOS2 :6030, 0 WAN)
    time.sleep(0.5)
    api("POST", f"/projects/{pid}/links/{lid}/stop_capture", {})
    time.sleep(0.5)
    pcap_dst = os.path.join(CAP_DIR, "openconfig-gnmi-fabric.pcap")
    with urllib.request.urlopen(f"{GNS3_SERVER}/v2/projects/{pid}/files/project-files/captures/openconfig-gnmi-fabric.pcap", timeout=30) as r:
        with open(pcap_dst, "wb") as f:
            f.write(r.read())
    pcap_bytes = os.path.getsize(pcap_dst)
    p_c1 = subprocess.run(["tcpdump", "-nn", "-r", pcap_dst, "host 10.140.10.10 and host 10.140.20.11 and port 6030"], capture_output=True, text=True)
    p_c2 = subprocess.run(["tcpdump", "-nn", "-r", pcap_dst, "host 10.140.10.10 and host 10.140.20.12 and port 6030"], capture_output=True, text=True)
    p_wan = subprocess.run(["tcpdump", "-nn", "-r", pcap_dst, "host 198.51.100.20"], capture_output=True, text=True)
    c1_pkts = len([l for l in p_c1.stdout.splitlines() if l.strip()])
    c2_pkts = len([l for l in p_c2.stdout.splitlines() if l.strip()])
    wan_pkts = len([l for l in p_wan.stdout.splitlines() if l.strip()])
    record("T6_GNMI_FABRIC_PCAP_DUAL_CEOS_ONLY_ZERO_WAN",
           pcap_bytes > 5000 and c1_pkts >= 20 and c2_pkts >= 10 and wan_pkts == 0,
           f"pcap_bytes={pcap_bytes}, ceos1_gnmi_pkts={c1_pkts}, ceos2_gnmi_pkts={c2_pkts}, wan_pkts={wan_pkts}")

    passed = sum(1 for ok, _ in results if ok)
    summary = f"SUMMARY: {passed}/{len(results)} PASS"
    print(summary)
    with open(os.path.join(CAP_DIR, "verify-output.txt"), "w") as f:
        f.write("\n".join(line for _, line in results) + "\n" + summary + "\n")
    assert passed == len(results), f"Verification failed: {summary}"


if __name__ == "__main__":
    main()
