#!/usr/bin/env python3
"""Automated pre/post validation for the Ansible + FRR BGP lab.

The expected state comes from group_vars/all.yml, the same source of truth
that drives the Jinja2 templates.
"""
import argparse
import json
import subprocess
import sys

import yaml

RESULTS = []


def record(ok, router, check, detail=""):
    RESULTS.append(ok)
    status = "PASS" if ok else "FAIL"
    print(f"[{status}] {router:<4} {check}" + (f" :: {detail}" if detail else ""))


def docker(*args, check=True):
    p = subprocess.run(["docker", *args], capture_output=True, text=True)
    if check and p.returncode != 0:
        raise RuntimeError(p.stderr.strip())
    return p


def vtysh_json(container, command):
    p = docker("exec", container, "vtysh", "-c", command, check=False)
    try:
        return json.loads(p.stdout)
    except json.JSONDecodeError:
        return {}


def vtysh_text(container, command):
    return docker("exec", container, "vtysh", "-c", command, check=False).stdout


def running(container):
    p = docker("inspect", "-f", "{{.State.Running}}", container, check=False)
    return p.stdout.strip() == "true"


def kernel_routes(container):
    return docker("exec", container, "ip", "route", check=False).stdout


def ping(container, src, dst):
    p = docker("exec", container, "ping", "-c", "3", "-W", "1", "-I", src, dst, check=False)
    return p.returncode == 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["pre", "post"], default="post")
    ap.add_argument("--vars", default="group_vars/all.yml")
    args = ap.parse_args()

    routers = yaml.safe_load(open(args.vars))["lab_routers"]
    names = sorted(routers)
    cname = {r: f"frr-bgp-{r}" for r in names}
    loop_ip = {r: routers[r]["loopback"].split("/")[0] for r in names}

    print(f"=== BGP validation: {args.mode.upper()} ===")

    # 1. Containers and interfaces (both modes)
    for r in names:
        up = running(cname[r])
        record(up, r, "container running")
        if not up:
            continue
        addrs = docker("exec", cname[r], "ip", "-br", "addr", check=False).stdout
        lo_ok = loop_ip[r] in addrs
        record(lo_ok, r, f"loopback {routers[r]['loopback']} configured")
        for i in routers[r]["interfaces"]:
            line = next((l for l in addrs.splitlines() if l.split()[0].split("@")[0] == i["name"]), "")
            ok = i["address"] in line and "UP" in line.split()[1:]
            record(ok, r, f"interface {i['name']} {i['address']} up", line.strip() or "missing")

    if args.mode == "pre":
        for r in names:
            if not running(cname[r]):
                continue
            summary = vtysh_json(cname[r], "show bgp summary json")
            peers = (summary.get("ipv4Unicast") or {}).get("peers") or {}
            record(not peers, r, "no BGP neighbors configured yet", f"{len(peers)} neighbors")
            bgp_routes = [l for l in kernel_routes(cname[r]).splitlines() if "/32" in l]
            record(not bgp_routes, r, "no remote loopback routes installed yet", "; ".join(bgp_routes))
    else:
        for r in names:
            if not running(cname[r]):
                continue
            summary = vtysh_json(cname[r], "show bgp summary json")
            peers = (summary.get("ipv4Unicast") or {}).get("peers") or {}
            planned = {n["address"]: n for n in routers[r]["neighbors"]}
            for addr, n in planned.items():
                state = (peers.get(addr) or {}).get("state", "missing")
                record(state == "Established", r, f"neighbor {n['name']} ({addr}) AS {n['remote_as']} Established", state)
            extra = sorted(set(peers) - set(planned))
            record(not extra, r, "no unexpected BGP neighbors", ", ".join(extra))

            bgp_table = vtysh_json(cname[r], "show ip bgp json")
            routes = bgp_table.get("routes") or {}
            rib = kernel_routes(cname[r])
            for o in names:
                if o == r:
                    continue
                prefix = f"{loop_ip[o]}/32"
                paths = routes.get(prefix) or []
                best = any((p.get("bestpath") is True) or (isinstance(p.get("bestpath"), dict) and p["bestpath"].get("overall", False)) for p in paths) if paths else False
                record(bool(paths) and best, r, f"BGP table has best path for {o} loopback {prefix}", f"{len(paths)} path(s)")
                record(any(l.split()[0] in (loop_ip[o], prefix) for l in rib.splitlines() if l.strip()), r, f"kernel FIB has route to {o} loopback {prefix}")

        # End-to-end data plane checks, loopback to loopback
        for a, b in [("r1", "r4"), ("r1", "r2"), ("r1", "r3"), ("r4", "r2"), ("r4", "r3")]:
            if running(cname[a]) and running(cname[b]):
                ok = ping(cname[a], loop_ip[a], loop_ip[b])
                record(ok, a, f"ping {loop_ip[a]} -> {b} loopback {loop_ip[b]}")

    total = len(RESULTS)
    failed = RESULTS.count(False)
    print(f"=== SUMMARY ({args.mode}): {total - failed}/{total} checks passed, {failed} failed ===")
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
