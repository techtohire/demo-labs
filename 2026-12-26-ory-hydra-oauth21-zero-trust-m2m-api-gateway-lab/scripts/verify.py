#!/usr/bin/env python3
"""End-to-end 6-check verification for ory/hydra v26.2.0 Zero-Trust OAuth 2.1 M2M API Gateway Lab."""
import json
import os
import pathlib
import struct
import subprocess
import sys
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get(
    "GNS3_PROJECT", "ag-demo-ory-hydra-oauth21-zero-trust-m2m-api-gateway-lab"
)
DEMO_ROOT = pathlib.Path(__file__).resolve().parent.parent
CAPTURES_DIR = DEMO_ROOT / "captures"
CAPTURES_DIR.mkdir(parents=True, exist_ok=True)


def api(method: str, path: str, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(
        f"{GNS3_SERVER}{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data else {},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read()
        return json.loads(raw.decode()) if raw else {}


def http_call(cid: str, method: str, url: str, form: dict | None = None, headers: dict | None = None, timeout: float = 3.0) -> tuple[int, str]:
    code = f"""
import urllib.parse, urllib.request, urllib.error
data = urllib.parse.urlencode({form!r}).encode() if {form is not None!r} else None
hdrs = {dict({"Content-Type":"application/x-www-form-urlencoded"} if form is not None else {}, **(headers or {}))!r}
req = urllib.request.Request({url!r}, data=data, method={method!r}, headers=hdrs)
try:
    with urllib.request.urlopen(req, timeout={timeout}) as r:
        print(r.status)
        print(r.read().decode())
except urllib.error.HTTPError as e:
    print(e.code)
    print(e.read().decode())
except Exception as e:
    print(0)
    print(str(e))
"""
    res = subprocess.run(["docker", "exec", cid, "python3", "-c", code], capture_output=True, text=True, check=True)
    lines = res.stdout.strip().splitlines()
    return int(lines[0]), "\n".join(lines[1:])


def analyze_pcap(pcap_path: pathlib.Path) -> dict:
    raw = pcap_path.read_bytes()
    if len(raw) < 24:
        return {"packets": 0, "pub_4444": 0, "adm_4445": 0, "wan_pkts": 0}
    magic = struct.unpack("<I", raw[:4])[0]
    endian = "<" if magic == 0xA1B2C3D4 else ">"
    off = 24
    pkts = p4444 = p4445 = wan = 0
    while off + 16 <= len(raw):
        _, _, incl_len, _ = struct.unpack(endian + "IIII", raw[off : off + 16])
        off += 16
        pkt = raw[off : off + incl_len]
        off += incl_len
        pkts += 1
        if len(pkt) < 34 or struct.unpack("!H", pkt[12:14])[0] != 0x0800:
            continue
        ihl = (pkt[14] & 0x0F) * 4
        proto = pkt[23]
        for ip in (".".join(str(b) for b in pkt[26:30]), ".".join(str(b) for b in pkt[30:34])):
            if not (ip.startswith("10.") or ip.startswith("224.") or ip.startswith("255.")):
                wan += 1
        if proto == 6 and len(pkt) >= 14 + ihl + 4:
            sport, dport = struct.unpack("!HH", pkt[14 + ihl : 14 + ihl + 4])
            if 4444 in (sport, dport):
                p4444 += 1
            if 4445 in (sport, dport):
                p4445 += 1
    return {"packets": pkts, "pub_4444": p4444, "adm_4445": p4445, "wan_pkts": wan}


def main():
    proj = next((p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME), None)
    if not proj:
        sys.exit(f"ERROR: Project {PROJECT_NAME} not found.")
    pid = proj["project_id"]
    nodes_list = api("GET", f"/v2/projects/{pid}/nodes")
    nodes = {n["name"]: n["properties"].get("container_id") for n in nodes_list}
    node_ids = {n["name"]: n["node_id"] for n in nodes_list}
    links = api("GET", f"/v2/projects/{pid}/links")

    cap_link = next(
        (lk for lk in links if {ep["node_id"] for ep in lk["nodes"]} == {node_ids["Edge-Firewall-FRR"], node_ids["Ory-Hydra-IdP"]}),
        None,
    )
    assert cap_link is not None, "Could not locate Ory-Hydra-IdP link"

    lines = []
    def log(msg: str):
        print(msg, flush=True)
        lines.append(msg)

    log("=== ory/hydra v26.2.0 Zero-Trust OAuth 2.1 M2M API Gateway Verification ===")
    cap_resp = api("POST", f"/v2/projects/{pid}/links/{cap_link['link_id']}/start_capture", {
        "capture_file_name": "hydra-oauth21-dmz.pcap",
        "data_link_type": "DLT_EN10MB",
    })
    pcap_filename = cap_resp.get("capture_file_path", "").split("/")[-1] or "hydra-oauth21-dmz.pcap"

    checks_passed = 0
    cli_cid = nodes["NetOps-M2M-Client"]
    core_cid = nodes["Core-API-Resource-Server"]
    try:
        # CHECK 1: Edge-Firewall-FRR DROPS unauthorized direct Client -> Ory Hydra Admin API (:4445)
        st_adm, _ = http_call(cli_cid, "GET", "http://10.184.20.10:4445/admin/clients", timeout=2.0)
        assert st_adm == 0, f"Direct Client->Hydra Admin :4445 was NOT blocked: {st_adm}"
        log("[PASS] Check 1: Edge-Firewall-FRR iptables-nft rule DROPPED unauthorized direct Client -> Ory Hydra Admin API (:4445).")
        checks_passed += 1

        # CHECK 2: NetOps-M2M-Client mints real OAuth 2.1 opaque access token via client_credentials (:4444)
        st_tok, body_tok = http_call(
            cli_cid,
            "POST",
            "http://10.184.20.10:4444/oauth2/token",
            form={
                "grant_type": "client_credentials",
                "client_id": "netops-ro-bot",
                "client_secret": "netops-ro-lab-secret",
                "scope": "netops:read_routes",
            },
        )
        tok_json = json.loads(body_tok)
        token = tok_json.get("access_token", "")
        assert st_tok == 200 and token and tok_json.get("scope") == "netops:read_routes", f"Token mint failed: {st_tok} {body_tok}"
        log(f"[PASS] Check 2: Ory Hydra v26.2.0 issued scoped OAuth 2.1 access token (scope='netops:read_routes', token_type='{tok_json.get('token_type')}').")
        checks_passed += 1

        # CHECK 3: Core-API-Resource-Server rejects missing/forged tokens (401) and allows valid scoped token (200 OK via live RFC 7662 introspection!)
        st_no, _ = http_call(cli_cid, "GET", "http://10.184.30.10:8080/routes")
        st_fake, _ = http_call(cli_cid, "GET", "http://10.184.30.10:8080/routes", headers={"Authorization": "Bearer ory_at_forged_invalid"})
        st_ok, body_ok = http_call(cli_cid, "GET", "http://10.184.30.10:8080/routes", headers={"Authorization": f"Bearer {token}"})
        assert st_no == 401 and st_fake == 401 and st_ok == 200 and "netops-ro-bot" in body_ok, f"Authz read failed: {st_no}/{st_fake}/{st_ok} {body_ok}"
        log("[PASS] Check 3: Core-API-Resource-Server enforced live RFC 7662 introspection — missing/forged tokens 401, valid scoped token 200 OK (subject=netops-ro-bot).")
        checks_passed += 1

        # CHECK 4: Least-Privilege Scope Enforcement — POST /flush-bgp DENIED (HTTP 403 insufficient_scope!)
        st_esc, body_esc = http_call(cli_cid, "POST", "http://10.184.30.10:8080/flush-bgp", form={}, headers={"Authorization": f"Bearer {token}"})
        assert st_esc == 403 and "insufficient_scope" in body_esc, f"Scope escalation was NOT denied: {st_esc} {body_esc}"
        log("[PASS] Check 4: Least-privilege OAuth 2.1 scope gate DENIED out-of-scope POST /flush-bgp with HTTP 403 (insufficient_scope).")
        checks_passed += 1

        # CHECK 5: Real-Time OAuth 2.1 Revocation (/oauth2/revoke) immediately invalidates previously valid token (HTTP 401)!
        st_rev, _ = http_call(
            cli_cid,
            "POST",
            "http://10.184.20.10:4444/oauth2/revoke",
            form={
                "token": token,
                "client_id": "netops-ro-bot",
                "client_secret": "netops-ro-lab-secret",
            },
        )
        st_post_rev, body_post_rev = http_call(cli_cid, "GET", "http://10.184.30.10:8080/routes", headers={"Authorization": f"Bearer {token}"})
        _, audit_body = http_call(core_cid, "GET", "http://127.0.0.1:8080/audit")
        (CAPTURES_DIR / "oauth21-audit-trail.json").write_text(
            json.dumps({"token_meta": {"scope": tok_json.get("scope"), "token_type": tok_json.get("token_type")}, "core_audit": json.loads(audit_body)}, indent=2) + "\n"
        )
        assert st_rev == 200 and st_post_rev == 401 and "token_inactive_or_revoked" in body_post_rev, f"Revocation failed: rev={st_rev} post={st_post_rev} {body_post_rev}"
        log("[PASS] Check 5: Instant OAuth 2.1 /oauth2/revoke succeeded (200) — follow-up GET /routes immediately rejected via RFC 7662 introspection (HTTP 401 token_inactive_or_revoked)!")
        checks_passed += 1
    finally:
        api("POST", f"/v2/projects/{pid}/links/{cap_link['link_id']}/stop_capture")
        time.sleep(1)

    # CHECK 6: Live Hydra DMZ Wire PCAP Audit (Public :4444 + Introspection :4445 + 0 WAN leaks)
    pcap_url = f"{GNS3_SERVER}/v2/projects/{pid}/files/project-files/captures/{pcap_filename}"
    pcap_dst = CAPTURES_DIR / "hydra-oauth21-dmz.pcap"
    with urllib.request.urlopen(pcap_url, timeout=30) as resp:
        pcap_dst.write_bytes(resp.read())
    stats = analyze_pcap(pcap_dst)
    assert stats["packets"] >= 30 and stats["pub_4444"] >= 10 and stats["adm_4445"] >= 15 and stats["wan_pkts"] == 0, f"Unexpected PCAP: {stats}"
    log(
        f"[PASS] Check 6: Live Ory Hydra DMZ PCAP verified ({pcap_dst.stat().st_size} bytes, "
        f"{stats['packets']} pkts: public_4444={stats['pub_4444']}, introspect_4445={stats['adm_4445']}, wan_pkts={stats['wan_pkts']})."
    )
    checks_passed += 1

    log(f"=== SUMMARY: {checks_passed}/6 CHECKS PASSED ===")
    (CAPTURES_DIR / "verify-output.txt").write_text("\n".join(lines) + "\n")
    sys.exit(0 if checks_passed == 6 else 1)


if __name__ == "__main__":
    main()
