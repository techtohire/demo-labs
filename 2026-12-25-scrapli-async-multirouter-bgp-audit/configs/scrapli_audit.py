#!/usr/bin/env python3
"""configs/scrapli_audit.py — Concurrent Scrapli SSHv2 Multi-Router eBGP Audit & Remediation."""
import concurrent.futures
import json
import sys
from pathlib import Path
from scrapli.driver import GenericDriver

INV_PATH = Path("/etc/scrapli/inventory.json")


def open_driver(router: dict, inv: dict, known_hosts: str | None = None) -> GenericDriver:
    return GenericDriver(
        host=router["host"],
        auth_username=inv["ssh_user"],
        auth_private_key=inv["ssh_key"],
        auth_strict_key=True,
        transport="system",
        ssh_known_hosts_file=known_hosts if known_hosts is not None else inv["known_hosts"],
        comms_prompt_pattern=r"[\$#]\s*$",
        timeout_socket=10,
        timeout_transport=10,
        timeout_ops=15,
    )


def _parse_vtysh_json(raw: str) -> dict:
    idx = raw.find("{")
    if idx == -1:
        return {}
    obj, _ = json.JSONDecoder().raw_decode(raw[idx:])
    return obj


def audit_router(router: dict, inv: dict) -> dict:
    with open_driver(router, inv) as conn:
        r_sum = conn.send_command('vtysh -c "show bgp ipv4 unicast summary json"')
        r_rt = conn.send_command('vtysh -c "show ip route bgp json"')
    summary = _parse_vtysh_json(r_sum.result)
    routes = _parse_vtysh_json(r_rt.result)
    peers = summary.get("peers", summary.get("ipv4Unicast", {}).get("peers", {}))
    peer_info = peers.get(router["peer_ip"], {})
    state = peer_info.get("state", "Missing")
    pfx_rcd = int(peer_info.get("pfxRcd", 0))
    has_expected = router["expected_bgp_prefix"] in routes
    compliant = (state == "Established") and (pfx_rcd >= 1) and has_expected
    return {
        "router": router["name"],
        "host": router["host"],
        "local_asn": router["local_asn"],
        "peer_ip": router["peer_ip"],
        "bgp_state": state,
        "pfx_rcd": pfx_rcd,
        "expected_prefix": router["expected_bgp_prefix"],
        "prefix_present": has_expected,
        "compliant": compliant,
    }


def remediate_core_r2(inv: dict) -> dict:
    r2 = [r for r in inv["routers"] if r["name"] == "Core-R2"][0]
    cmd = (
        'vtysh -c "configure terminal" '
        '-c "router bgp 65102" '
        '-c "no neighbor 10.84.100.1 shutdown" '
        '-c "address-family ipv4 unicast" '
        '-c "network 10.84.222.0/24" '
        '-c "exit-address-family" '
        '-c "end" -c "write memory"'
    )
    with open_driver(r2, inv) as conn:
        res = conn.send_command(cmd)
    return {"router": "Core-R2", "failed": res.failed, "output": res.result.strip()}


def test_mitm_guard(inv: dict) -> dict:
    empty_kh = "/tmp/empty_known_hosts"
    Path(empty_kh).write_text("")
    r1 = inv["routers"][0]
    try:
        with open_driver(r1, inv, known_hosts=empty_kh) as conn:
            conn.send_command("hostname")
        return {"blocked": False, "error": ""}
    except Exception as exc:
        return {"blocked": True, "error": str(exc)[:180]}


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "audit"
    inv = json.loads(INV_PATH.read_text())
    if mode == "mitm_test":
        print(json.dumps(test_mitm_guard(inv)))
        return
    if mode == "remediate":
        print(json.dumps(remediate_core_r2(inv)))
        return
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(inv["routers"])) as ex:
        rows = list(ex.map(lambda r: audit_router(r, inv), inv["routers"]))
    out = {
        "all_compliant": all(r["compliant"] for r in rows),
        "routers": rows,
    }
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
