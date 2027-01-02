#!/usr/bin/env python3
"""
Operational Testing & Protocol Verification Suite for the 20-container multi-protocol lab.
Runs live probes directly inside Containerlab containers and reports honest PASS/FAIL results.
"""
import argparse
import re
import subprocess
import sys
import time


def cname(node):
    return f"clab-ai-multiprotocol-lab-{node}"


def run_node(node, cmd_list, timeout=20):
    res = subprocess.run(
        ["sudo", "-n", "docker", "exec", cname(node)] + cmd_list,
        text=True,
        capture_output=True,
        timeout=timeout,
    )
    return res.returncode, res.stdout + res.stderr


def ping_from(src_node, dst_ip, count=3, timeout_s=1, src_ip=None):
    args = ["ping", "-c", str(count), "-W", str(timeout_s)]
    if src_ip:
        args += ["-I", src_ip]
    args.append(dst_ip)
    rc, out = run_node(src_node, args, timeout=count * timeout_s + 8)
    m_loss = re.search(r"(\d+)% packet loss", out)
    loss = int(m_loss.group(1)) if m_loss else (0 if rc == 0 else 100)
    m_rtt = re.search(r"avg/max\s*=\s*[\d.]+/([\d.]+)/", out)
    rtt = f"{m_rtt.group(1)} ms" if m_rtt else "n/a"
    return (loss < 100), loss, rtt, out


def check_protocols():
    print("=" * 72)
    print("PROTOCOL CONTROL-PLANE & DATA-PLANE VERIFICATION")
    print("=" * 72)

    print("\n--- [OSPF Underlay] spine1 neighbors ---")
    _, out = run_node("spine1", ["sr_cli", "show network-instance default protocols ospf neighbor"])
    print(out.strip())

    print("\n--- [BGP EVPN Overlay] spine1 BGP summary ---")
    _, out = run_node("spine1", ["sr_cli", "show network-instance default protocols bgp summary"])
    print(out.strip())

    print("\n--- [BGP EVPN Routes] leaf1 EVPN Type-2 (MAC/IP) & Type-5 (IP-Prefix) routes ---")
    _, out2 = run_node("leaf1", ["sr_cli", "show network-instance default protocols bgp routes evpn route-type 2 summary"])
    print(out2.strip())
    _, out5 = run_node("leaf1", ["sr_cli", "show network-instance default protocols bgp routes evpn route-type 5 summary"])
    print(out5.strip())

    print("\n--- [VXLAN Tunnels] leaf1 vxlan0 tunnel interfaces ---")
    _, out = run_node("leaf1", ["sr_cli", "show tunnel-interface vxlan0 vxlan-interface * brief"])
    print(out.strip())

    print("\n--- [BGP WAN] wan-r1 BGP summary ---")
    _, out = run_node("wan-r1", ["vtysh", "-c", "show bgp ipv4 unicast summary"])
    print(out.strip())

    print("\n--- [BGP Branch] br-r1 BGP summary ---")
    _, out = run_node("br-r1", ["vtysh", "-c", "show bgp ipv4 unicast summary"])
    print(out.strip())

    # Prime LISP hosts so dynamic-EID registers before inspecting MS/MR
    run_node("lisp-a", ["ping", "-c", "2", "-W", "1", "10.50.0.1"])
    run_node("lisp-b", ["ping", "-c", "2", "-W", "1", "10.50.0.1"])
    time.sleep(2)
    run_node("lisp-a", ["ping", "-c", "2", "-W", "1", "10.50.0.20"])
    time.sleep(1)

    print("\n--- [LISP Map-Server] lisp-msmr registrations ---")
    _, out = run_node("lisp-msmr", ["iol-cli", "show lisp instance-id 0 ipv4 server"])
    print(out.strip())

    print("\n--- [LISP xTR Map-Cache] xtr-site-a map-cache ---")
    _, out = run_node("xtr-site-a", ["iol-cli", "show lisp instance-id 0 ipv4 map-cache"])
    print(out.strip())


def run_reachability_matrix():
    print("=" * 72)
    print("OPERATIONAL TEST 1: FULL HOST-TO-HOST REACHABILITY MATRIX")
    print("=" * 72)
    # Prime ARP & LISP first
    for h, gw in [
        ("t1-h1", "10.10.1.1"), ("t1-h2", "10.10.1.1"), ("t1-app", "10.10.2.1"),
        ("t2-h1", "10.20.1.1"), ("t2-h2", "10.20.2.1"),
        ("lisp-a", "10.50.0.1"), ("lisp-b", "10.50.0.1"), ("br-h1", "10.60.0.1"),
    ]:
        run_node(h, ["ping", "-c", "1", "-W", "1", gw])
    time.sleep(1)

    matrix_checks = [
        ("t1-h1",  "10.10.1.20", "t1-h2",  "DC Tenant 1 L2 VXLAN (EVPN Type-2, leaf1->leaf2)"),
        ("t1-h1",  "10.10.2.10", "t1-app", "DC Tenant 1 L3 VXLAN (EVPN Type-5, leaf1->leaf3)"),
        ("t1-h2",  "10.10.2.10", "t1-app", "DC Tenant 1 L3 VXLAN (EVPN Type-5, leaf2->leaf3)"),
        ("t2-h1",  "10.20.2.10", "t2-h2",  "DC Tenant 2 L3 VXLAN (VRF-T2 isolated, leaf1->leaf3)"),
        ("t1-h1",  "10.60.0.10", "br-h1",  "Site A DC (T1) -> Site B Branch over BGP WAN"),
        ("t1-app", "10.60.0.10", "br-h1",  "Site A App (T1) -> Site B Branch over BGP WAN"),
        ("br-h1",  "10.10.1.10", "t1-h1",  "Site B Branch -> Site A DC (T1) over BGP WAN"),
        ("lisp-a", "10.50.0.20", "lisp-b", "LISP Mobile Site A -> Site B (same /24 over UDP 4341)"),
        ("t1-h1",  "10.50.0.10", "lisp-a", "Site A DC (T1) -> LISP Mobile Host (10.50.0.10)"),
        ("br-h1",  "10.50.0.10", "lisp-a", "Site B Branch -> LISP Mobile Host (10.50.0.10)"),
    ]

    passed = 0
    print(f"{'SRC':<8} {'DST_NODE':<8} {'DST_IP':<13} {'STATUS':<8} {'LOSS':<6} {'AVG_RTT':<10} PATH")
    print("-" * 92)
    for src, dst_ip, dst_name, desc in matrix_checks:
        # Warm-up 1 packet for on-demand LISP/ARP resolution
        ping_from(src, dst_ip, count=1, timeout_s=1)
        ok, loss, rtt, _ = ping_from(src, dst_ip, count=3, timeout_s=1)
        status = "PASS" if ok else "FAIL"
        if ok:
            passed += 1
        print(f"{src:<8} {dst_name:<8} {dst_ip:<13} {status:<8} {loss:>3}%   {rtt:<10} {desc}")
    print("-" * 92)
    print(f"REACHABILITY MATRIX RESULT: {passed}/{len(matrix_checks)} PASSED")
    return passed == len(matrix_checks)


def run_tenant_isolation():
    print("\n" + "=" * 72)
    print("OPERATIONAL TEST 2: TENANT ISOLATION (TRAFFIC THAT MUST FAIL)")
    print("=" * 72)
    must_fail = [
        ("t1-h1", "10.20.1.10", "t2-h1", "Tenant 1 (VRF-T1) -> Tenant 2 (VRF-T2) on same leaf1"),
        ("t1-h1", "10.20.2.10", "t2-h2", "Tenant 1 (VRF-T1) -> Tenant 2 (VRF-T2) across fabric"),
        ("t2-h1", "10.10.1.10", "t1-h1", "Tenant 2 (VRF-T2) -> Tenant 1 (VRF-T1) reverse"),
        ("t2-h1", "10.60.0.10", "br-h1", "Tenant 2 (VRF-T2) -> Site B Branch (must not leak to WAN)"),
    ]
    isolated = 0
    print(f"{'SRC':<8} {'DST_NODE':<8} {'DST_IP':<13} {'EXPECTED':<11} {'ACTUAL':<11} {'LOSS':<6} CHECK")
    print("-" * 92)
    for src, dst_ip, dst_name, desc in must_fail:
        ok, loss, _rtt, _ = ping_from(src, dst_ip, count=3, timeout_s=1)
        actual = "BLOCKED" if not ok else "LEAKED!"
        if not ok:
            isolated += 1
        print(f"{src:<8} {dst_name:<8} {dst_ip:<13} {'MUST_FAIL':<11} {actual:<11} {loss:>3}%   {desc}")
    print("-" * 92)
    print(f"TENANT ISOLATION RESULT: {isolated}/{len(must_fail)} ISOLATED (100% expected loss)")
    return isolated == len(must_fail)


def run_lisp_mobility():
    print("\n" + "=" * 72)
    print("OPERATIONAL TEST 3: LIVE LISP WORKLOAD MOBILITY (SITE A -> SITE B)")
    print("=" * 72)
    print("\n[BEFORE MOVE] Map-Server registrations on lisp-msmr:")
    _, before_ms = run_node("lisp-msmr", ["iol-cli", "show lisp instance-id 0 ipv4 server"])
    print(before_ms.strip())

    print("\n[MOVING] Detaching 10.50.0.10/24 from Site A (lisp-a) and attaching SAME IP to Site B (lisp-b)...")
    run_node("lisp-a", ["sh", "-c", "ip addr del 10.50.0.10/24 dev eth1; ip addr add 10.50.0.30/24 dev eth1; ping -c 2 -W 1 10.50.0.1 >/dev/null"])
    run_node("lisp-b", ["sh", "-c", "ip addr add 10.50.0.10/24 dev eth1; ping -c 2 -W 1 -I 10.50.0.10 10.50.0.1 >/dev/null"])
    time.sleep(3)

    print("\n[AFTER MOVE] Map-Server registrations on lisp-msmr (expect 10.50.0.10/32 -> 10.255.0.12):")
    _, after_ms = run_node("lisp-msmr", ["iol-cli", "show lisp instance-id 0 ipv4 server"])
    print(after_ms.strip())

    # Ping the moved IP 10.50.0.10 from Site A mobile peer (10.50.0.30), Site A DC (t1-h1), and Site B Branch (br-h1)
    checks = [
        ("lisp-a", "10.50.0.10", "Site A mobile peer (10.50.0.30) -> moved 10.50.0.10 at Site B"),
        ("t1-h1",  "10.50.0.10", "Site A DC Tenant 1 (10.10.1.10) -> moved 10.50.0.10 at Site B"),
        ("br-h1",  "10.50.0.10", "Site B Branch LAN (10.60.0.10)  -> moved 10.50.0.10 at Site B"),
    ]
    passed = 0
    print("\n[POST-MOVE CONNECTIVITY PROBES]")
    for src, dst_ip, desc in checks:
        ping_from(src, dst_ip, count=1, timeout_s=1)
        ok, loss, rtt, _ = ping_from(src, dst_ip, count=3, timeout_s=1)
        status = "PASS" if ok else "FAIL"
        if ok:
            passed += 1
        print(f"  [{status}] {src:<7} -> {dst_ip:<11} loss={loss:>3}% rtt={rtt:<9} ({desc})")

    print("\n[AFTER MOVE] Map-Cache on xtr-site-a (expect 10.50.0.10/32 -> RLOC 10.255.0.12):")
    _, xtra_mc = run_node("xtr-site-a", ["iol-cli", "show lisp instance-id 0 ipv4 map-cache"])
    print(xtra_mc.strip())

    # Check that 10.50.0.10/32 is now registered under 10.255.0.12
    rloc_moved = bool(re.search(r"10\.255\.0\.12.*10\.50\.0\.10/32|10\.50\.0\.10/32.*10\.255\.0\.12", after_ms))
    print(f"\nLISP MOBILITY RESULT: rloc_updated_to_site_b={rloc_moved}, probes={passed}/{len(checks)}")
    return rloc_moved and (passed == len(checks))


def run_srl_stdin(node, text):
    res = subprocess.run(
        ["sudo", "-n", "docker", "exec", "-i", cname(node), "sr_cli"],
        input=text,
        text=True,
        capture_output=True,
        timeout=30,
    )
    return res.returncode, res.stdout + res.stderr


def run_link_failure(restore=True):
    print("\n" + "=" * 72)
    print("OPERATIONAL TEST 4: LIVE LINK & PRIMARY WAN FAILURE + RECONVERGENCE")
    print("=" * 72)
    print("\n[FAILURE 1] Disabling Site A fabric uplink spine1:ethernet-1/1 (leaf1 primary spine)...")
    run_srl_stdin("spine1", "enter candidate\nset / interface ethernet-1/1 admin-state disable\ncommit stay\n")
    print("[FAILURE 2] Failing primary WAN path (pausing wan-r1 — drops wan-r1 <-> br-r1 / leaf4 / LISP)...")
    subprocess.run(["sudo", "-n", "docker", "pause", cname("wan-r1")], check=True)
    print("Waiting 14s for OSPF + BGP hold timers (3s/9s) to reconverge onto spine2 & wan-r2...")
    time.sleep(14)

    print("\n[CONVERGED STATE] leaf1 OSPF neighbors (spine1 down, spine2 FULL):")
    _, out = run_node("leaf1", ["sr_cli", "show network-instance default protocols ospf neighbor"])
    print(out.strip())

    print("\n[CONVERGED STATE] br-r1 BGP routes to Site A DC (converged onto wan-r2 10.100.11.1):")
    _, out = run_node("br-r1", ["vtysh", "-c", "show ip bgp 10.10.1.0/24"])
    print(out.strip())

    failover_checks = [
        ("t1-h1", "10.10.2.10", "DC Tenant 1 L3 VXLAN via spine2 backup path"),
        ("t1-h1", "10.60.0.10", "Site A DC -> Site B Branch via spine2 + wan-r2 backup path"),
        ("br-h1", "10.50.0.10", "Site B Branch -> LISP Mobile host during WAN primary outage"),
        ("t1-h1", "10.50.0.10", "Site A DC -> LISP Mobile host at Site B via spine2 + wan-r2"),
    ]
    passed = 0
    print("\n[DURING-OUTAGE CONNECTIVITY PROBES]")
    for src, dst_ip, desc in failover_checks:
        ok, loss, rtt, _ = ping_from(src, dst_ip, count=3, timeout_s=1)
        status = "PASS" if ok else "FAIL"
        if ok:
            passed += 1
        print(f"  [{status}] {src:<7} -> {dst_ip:<11} loss={loss:>3}% rtt={rtt:<9} ({desc})")

    if restore:
        run_link_restore()
    print(f"LINK FAILURE & RECONVERGENCE RESULT: {passed}/{len(failover_checks)} SURVIVED")
    return passed == len(failover_checks)


def run_link_restore():
    print("\n[RESTORE] Re-enabling spine1:ethernet-1/1 and unpausing wan-r1...")
    run_srl_stdin("spine1", "enter candidate\nset / interface ethernet-1/1 admin-state enable\ncommit stay\n")
    subprocess.run(["sudo", "-n", "docker", "unpause", cname("wan-r1")], check=False)
    time.sleep(8)
    print("[RESTORED] Primary fabric uplink and wan-r1 back online.")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("step", choices=["protocols", "matrix", "isolation", "mobility", "failover", "failover-down", "failover-restore", "all"])
    args = ap.parse_args()
    ok = True
    if args.step in ("protocols", "all"):
        check_protocols()
    if args.step in ("matrix", "all"):
        ok &= run_reachability_matrix()
    if args.step in ("isolation", "all"):
        ok &= run_tenant_isolation()
    if args.step in ("mobility", "all"):
        ok &= run_lisp_mobility()
    if args.step in ("failover", "all"):
        ok &= run_link_failure(restore=True)
    if args.step == "failover-down":
        ok &= run_link_failure(restore=False)
    if args.step == "failover-restore":
        run_link_restore()
    sys.exit(0 if ok else 1)
