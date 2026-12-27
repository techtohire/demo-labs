#!/usr/bin/env python3
"""Automated 6-check end-to-end verification for OAuth2-Proxy v7.15.6 Zero-Trust OIDC Gateway GNS3 Lab."""
import json
import os
import pathlib
import subprocess
import sys
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-oauth2-proxy-zero-trust-oidc-gateway"
BASE_DIR = pathlib.Path(__file__).resolve().parent.parent
CAP_DIR = BASE_DIR / "captures"
CAP_DIR.mkdir(parents=True, exist_ok=True)


def api(method, path, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        f"{GNS3_SERVER}/v2{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data else {},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        body = resp.read().decode()
        return json.loads(body) if body else {}


def get_lab():
    projs = [p for p in api("GET", "/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise RuntimeError(f"GNS3 project {PROJECT_NAME} not found")
    pid = projs[0]["project_id"]
    nodes = api("GET", f"/projects/{pid}/nodes")
    links = api("GET", f"/projects/{pid}/links")
    cids = {n["name"]: n["properties"]["container_id"] for n in nodes if n["node_type"] == "docker"}
    nids = {n["name"]: n["node_id"] for n in nodes}
    dmz_link = None
    for lk in links:
        ids = {x["node_id"] for x in lk["nodes"]}
        if nids["Edge-FRR"] in ids and nids["OAuth2-Proxy-GW"] in ids:
            dmz_link = lk["link_id"]
            break
    return pid, cids, dmz_link


def dexec(cid, cmd):
    return subprocess.run(["docker", "exec", cid, "sh", "-c", cmd], capture_output=True, text=True)


def http_req(cid, url, headers=None, timeout=3.0):
    hdrs = headers or {}
    script = f"""
import json, urllib.request, urllib.error
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None
opener = urllib.request.build_opener(NoRedirect)
req = urllib.request.Request({url!r}, headers={hdrs!r})
try:
    with opener.open(req, timeout={timeout}) as r:
        print(json.dumps({{"status": r.status, "body": r.read().decode("utf-8", "ignore")}}))
except urllib.error.HTTPError as e:
    print(json.dumps({{"status": e.code, "body": e.read().decode("utf-8", "ignore")[:300]}}))
except Exception as e:
    print(json.dumps({{"status": 0, "error": str(e)}}))
"""
    res = dexec(cid, f"python3 - <<'EOF'\n{script}\nEOF")
    return json.loads(res.stdout.strip())


def main():
    pid, cids, dmz_link = get_lab()
    wan, edge, gw, app = cids["WAN-Client"], cids["Edge-FRR"], cids["OAuth2-Proxy-GW"], cids["Internal-App-IdP"]
    results = []

    def record(num, name, ok, detail):
        status = "PASS" if ok else "FAIL"
        results.append((num, name, ok, detail))
        print(f"[CHECK {num}/6] {status} — {name}")
        print(f"    {detail}")

    # CHECK 1: OAuth2-Proxy v7.15.6 health, OIDC JWKS discovery & air-gapped OOB-NAT
    ver = dexec(gw, "/usr/local/bin/oauth2-proxy --version").stdout.strip()
    ping = http_req(wan, "http://172.16.250.10:4180/ping")
    jwks_res = http_req(gw, "http://10.250.30.10:5556/jwks.json")
    oob_state = dexec(gw, "cat /sys/class/net/eth1/operstate").stdout.strip()
    (CAP_DIR / "oidc-jwks-snapshot.json").write_text(jwks_res.get("body", "{}"), encoding="utf-8")
    c1_ok = ("v7." in ver) and (ping["status"] == 200) and (jwks_res["status"] == 200) and (oob_state == "down")
    record(1, "OAuth2-Proxy v7.15.6 health, OIDC RS256 JWKS & air-gapped OOB-NAT", c1_ok,
           f"ver={ver} | ping={ping['status']} {ping.get('body','').strip()} | jwks={jwks_res['status']} | OOB-eth1={oob_state}")

    # Start GNS3 wire PCAP on Edge-FRR:eth1 <-> OAuth2-Proxy-GW:eth0 for Checks 2-5
    try:
        api("POST", f"/projects/{pid}/links/{dmz_link}/stop_capture")
    except Exception:
        pass
    api("POST", f"/projects/{pid}/links/{dmz_link}/start_capture",
        {"capture_file_name": "oauth2-proxy-zt-dmz.pcap", "data_link_type": "DLT_EN10MB"})
    time.sleep(1)

    # CHECK 2: Zero-Trust L3/L4 perimeter isolation — direct WAN -> Internal-Admin-App:8080 MUST be DROPPED!
    bypass = http_req(wan, "http://10.250.30.10:8080/api/secrets", timeout=1.5)
    fw_out = dexec(edge, "iptables-nft -L FORWARD -v -n -x").stdout
    drop_pkts = 0
    for line in fw_out.splitlines():
        if "wan_bypass_drop" in line and "DROP" in line:
            drop_pkts = int(line.split()[0])
    c2_ok = (bypass["status"] == 0) and (drop_pkts >= 1)
    record(2, "Zero-Trust Edge-FRR ACL blocks direct WAN->Internal-App bypass", c2_ok,
           f"direct_status={bypass['status']} ({bypass.get('error','')[:45]}) | edge_wan_bypass_drops={drop_pkts}")

    # CHECK 3: Fail-closed unauthenticated request to OAuth2-Proxy blocked (403/401/302)
    unauth = http_req(wan, "http://172.16.250.10:4180/api/secrets")
    c3_ok = unauth["status"] in (302, 401, 403) and ("GRANTED" not in unauth.get("body", ""))
    record(3, "Unauthenticated WAN request fail-closed blocked by OAuth2-Proxy", c3_ok,
           f"unauth_status={unauth['status']} (zero internal payload leaked)")

    # CHECK 4: Cryptographic forged JWT & unauthorized email-domain JWT BOTH rejected!
    good_tok = json.loads(http_req(wan, "http://10.250.30.10:5556/issue?email=alice@corp.example")["body"])["id_token"]
    evil_tok = json.loads(http_req(wan, "http://10.250.30.10:5556/issue?email=attacker@evil.example")["body"])["id_token"]
    # Tamper signature bytes on good_tok
    parts = good_tok.split(".")
    forged_tok = f"{parts[0]}.{parts[1]}.{'A' * len(parts[2])}"

    r_forged = http_req(wan, "http://172.16.250.10:4180/api/secrets", headers={"Authorization": f"Bearer {forged_tok}"})
    r_evil = http_req(wan, "http://172.16.250.10:4180/api/secrets", headers={"Authorization": f"Bearer {evil_tok}"})
    c4_ok = (r_forged["status"] in (302, 401, 403)) and (r_evil["status"] in (302, 401, 403)) and ("GRANTED" not in r_evil.get("body", ""))
    record(4, "Forged RS256 JWT & wrong email-domain JWT both rejected", c4_ok,
           f"forged_jwt_status={r_forged['status']} | evil_domain_jwt_status={r_evil['status']}")

    # CHECK 5: Verified RS256 JWT for alice@corp.example -> proxied with X-Forwarded-Email header injection!
    r_good = http_req(wan, "http://172.16.250.10:4180/api/secrets", headers={"Authorization": f"Bearer {good_tok}"})
    good_json = json.loads(r_good["body"]) if r_good["status"] == 200 else {}
    c5_ok = (
        r_good["status"] == 200
        and good_json.get("access") == "GRANTED_VIA_OAUTH2_PROXY"
        and good_json.get("verified_email") == "alice@corp.example"
        and good_json.get("proxied_by_ip") == "172.16.250.10"
    )
    (CAP_DIR / "verified-identity-response.json").write_text(json.dumps(good_json, indent=2), encoding="utf-8")
    record(5, "Verified RS256 JWT proxied with X-Forwarded-Email identity injection", c5_ok,
           f"status={r_good['status']} | email={good_json.get('verified_email')} | proxied_by={good_json.get('proxied_by_ip')}")

    # CHECK 6: Stop capture & download wire-level DMZ PCAP + OAuth2-Proxy audit logs
    time.sleep(1)
    api("POST", f"/projects/{pid}/links/{dmz_link}/stop_capture")
    pcap_path = CAP_DIR / "oauth2-proxy-zt-dmz.pcap"
    with urllib.request.urlopen(
        f"{GNS3_SERVER}/v2/projects/{pid}/files/project-files/captures/oauth2-proxy-zt-dmz.pcap",
        timeout=20,
    ) as resp:
        pcap_path.write_bytes(resp.read())
    proxy_log = dexec(gw, "cat /tmp/oauth2-proxy.log").stdout
    (CAP_DIR / "oauth2-proxy-access.log").write_text(proxy_log, encoding="utf-8")
    pcap_size = pcap_path.stat().st_size
    c6_ok = (pcap_size > 2048) and ("alice@corp.example" in proxy_log)
    record(6, "Wire-level DMZ PCAP & OAuth2-Proxy identity audit logs captured", c6_ok,
           f"pcap_bytes={pcap_size} | log_lines={len(proxy_log.splitlines())}")

    passed = sum(1 for _, _, ok, _ in results if ok)
    print(f"\nSUMMARY: {passed}/6 CHECKS PASSED")
    sys.exit(0 if passed == 6 else 1)


if __name__ == "__main__":
    main()
