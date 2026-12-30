#!/usr/bin/env python3
"""
End-to-end 6-check verification for LLDAP v0.6.4 Zero-Trust Segmented LDAPv3 RBAC Lab.
Captures live wire PCAP on Edge-Firewall-FRR <-> LLDAP-Server link and saves proof artifacts.
"""
import json
import os
import pathlib
import struct
import subprocess
import time
import urllib.request

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = "ag-demo-lldap-segmented-ldap-rbac-netops-auth-lab"
DEMO_DIR = pathlib.Path(__file__).resolve().parent.parent
CAP_DIR = DEMO_DIR / "captures"


def api(method, path, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        f"{GNS3_SERVER}{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data else {},
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        b = resp.read()
        return json.loads(b) if b else {}


def dexec(cid, cmd):
    return subprocess.check_output(["docker", "exec", cid, "sh", "-c", cmd], text=True, stderr=subprocess.STDOUT)


def parse_pcap_stats(pcap_path):
    raw = pathlib.Path(pcap_path).read_bytes()
    if len(raw) < 24:
        return 0, 0, 0, 0, 0
    off = 24
    total = ldap_3890 = gql_17170 = wan_pkts = 0
    while off + 16 <= len(raw):
        ts_s, ts_u, incl_len, orig_len = struct.unpack("<IIII", raw[off:off + 16])
        off += 16
        pkt = raw[off:off + incl_len]
        off += incl_len
        total += 1
        if len(pkt) >= 34 and pkt[12:14] == b"\x08\x00":
            ihl = (pkt[14] & 0x0F) * 4
            proto = pkt[23]
            src_ip = pkt[26:30]
            dst_ip = pkt[30:34]
            if not (src_ip[0] == 10 and dst_ip[0] == 10):
                if not (dst_ip[0] >= 224 or dst_ip == b"\xff\xff\xff\xff"):
                    wan_pkts += 1
            if proto == 6 and len(pkt) >= 14 + ihl + 4:
                sport, dport = struct.unpack("!HH", pkt[14 + ihl:14 + ihl + 4])
                if 3890 in (sport, dport):
                    ldap_3890 += 1
                if 17170 in (sport, dport):
                    gql_17170 += 1
    return len(raw), total, ldap_3890, gql_17170, wan_pkts


def main():
    CAP_DIR.mkdir(parents=True, exist_ok=True)
    projs = [p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise SystemExit(f"Project {PROJECT_NAME} not found.")
    pid = projs[0]["project_id"]
    nodes_list = api("GET", f"/v2/projects/{pid}/nodes")
    nodes = {n["name"]: n["properties"]["container_id"] for n in nodes_list}
    node_ids = {n["name"]: n["node_id"] for n in nodes_list}

    # Find link between Edge-Firewall-FRR and LLDAP-Server for live PCAP
    links = api("GET", f"/v2/projects/{pid}/links")
    cap_link_id = None
    for lk in links:
        ids = {ep["node_id"] for ep in lk["nodes"]}
        if {node_ids["Edge-Firewall-FRR"], node_ids["LLDAP-Server"]} == ids:
            cap_link_id = lk["link_id"]
            break
    if not cap_link_id:
        raise SystemExit("Identity zone link not found.")

    api("POST", f"/v2/projects/{pid}/links/{cap_link_id}/start_capture", {
        "capture_file_name": "lldap_identity_zone.pcap",
        "data_link_type": "DLT_EN10MB",
    })
    time.sleep(0.5)

    lines = ["=== LLDAP v0.6.4 Segmented Zero-Trust LDAPv3 RBAC Verification ==="]
    passed = 0
    cli = nodes["NetOps-Client"]
    gw = nodes["Core-NetOps-Gateway"]
    ldap = nodes["LLDAP-Server"]

    try:
        # Check 1: Firewall drops direct Client -> LLDAP (:3890 and :17170)
        c1 = dexec(cli, """python3 - <<'PY'
import socket
res = {}
for p in (3890, 17170):
    try:
        s = socket.create_connection(("10.187.30.10", p), timeout=2)
        s.close()
        res[p] = "OPEN"
    except Exception:
        res[p] = "DROPPED"
print(res)
PY""").strip()
        if "'DROPPED'" in c1 and "'OPEN'" not in c1:
            passed += 1
            lines.append(f"[PASS] Check 1: Edge-Firewall-FRR iptables-nft DROPPED direct NetOps-Client -> LLDAP-Server bypass ({c1}).")
        else:
            lines.append(f"[FAIL] Check 1: Unexpected direct access: {c1}")

        # Check 2: Provision groups & users via real LLDAP v0.6.4 GraphQL API + fail-closed 401 on bad creds
        prov = dexec(gw, """python3 - <<'PY'
import urllib.request, json
req = urllib.request.Request("http://10.187.30.10:17170/auth/simple/login",
    data=json.dumps({"username":"admin","password":"LabAdminPass180!"}).encode(),
    headers={"Content-Type":"application/json"})
tok = json.loads(urllib.request.urlopen(req, timeout=5).read())["token"]
def gql(q):
    r = urllib.request.Request("http://10.187.30.10:17170/api/graphql",
        data=json.dumps({"query": q}).encode(),
        headers={"Content-Type":"application/json","Authorization": f"Bearer {tok}"})
    return json.loads(urllib.request.urlopen(r, timeout=5).read())
g1 = gql('mutation { createGroup(name: "netops_admins") { id displayName } }')["data"]["createGroup"]
g2 = gql('mutation { createGroup(name: "netops_readonly") { id displayName } }')["data"]["createGroup"]
u1 = gql('mutation { createUser(user: {id: "netops-admin", email: "netops-admin@netops.lab", displayName: "NetOps Admin"}) { id } }')
u2 = gql('mutation { createUser(user: {id: "readonly-auditor", email: "readonly@netops.lab", displayName: "ReadOnly Auditor"}) { id } }')
gql(f'mutation {{ addUserToGroup(userId: "netops-admin", groupId: {g1["id"]}) {{ ok }} }}')
gql(f'mutation {{ addUserToGroup(userId: "readonly-auditor", groupId: {g2["id"]}) {{ ok }} }}')
print(json.dumps({"token": tok, "admin_gid": g1["id"], "ro_gid": g2["id"]}))
PY""").strip()
        prov_data = json.loads(prov)
        tok = prov_data["token"]
        admin_gid = prov_data["admin_gid"]
        dexec(ldap, f"/usr/local/bin/lldap_set_password --base-url http://127.0.0.1:17170 --token '{tok}' --username netops-admin --password 'NetOpsAdmin#180'")
        dexec(ldap, f"/usr/local/bin/lldap_set_password --base-url http://127.0.0.1:17170 --token '{tok}' --username readonly-auditor --password 'ReadOnlyAudit#180'")

        c2 = dexec(cli, """python3 - <<'PY'
import urllib.request, urllib.error, base64
def call(path, auth=None, method="GET"):
    hdrs = {}
    if auth:
        hdrs["Authorization"] = "Basic " + base64.b64encode(auth.encode()).decode()
    req = urllib.request.Request(f"http://10.187.20.10:8080{path}", method=method, headers=hdrs)
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()
s_noauth, _ = call("/bgp/status")
s_badpw, _ = call("/bgp/status", "netops-admin:WrongPassword!")
print(s_noauth, s_badpw)
PY""").strip()
        if c2 == "401 401":
            passed += 1
            lines.append(f"[PASS] Check 2: LLDAP GraphQL provisioned groups/users (admin_gid={admin_gid}) & Gateway rejected unauth/bad-password ({c2}).")
        else:
            lines.append(f"[FAIL] Check 2: {c2}")

        # Check 3: Live LDAPv3 RBAC Enforcement (readonly-auditor vs netops-admin)
        c3 = dexec(cli, """python3 - <<'PY'
import urllib.request, urllib.error, base64, json
def call(path, auth, method="GET"):
    hdrs = {"Authorization": "Basic " + base64.b64encode(auth.encode()).decode()}
    req = urllib.request.Request(f"http://10.187.20.10:8080{path}", method=method, headers=hdrs)
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode())
ro_get = call("/bgp/status", "readonly-auditor:ReadOnlyAudit#180", "GET")
ro_post = call("/bgp/reset", "readonly-auditor:ReadOnlyAudit#180", "POST")
adm_get = call("/bgp/status", "netops-admin:NetOpsAdmin#180", "GET")
adm_post = call("/bgp/reset", "netops-admin:NetOpsAdmin#180", "POST")
print(json.dumps({
    "ro_get": ro_get[0], "ro_groups": ro_get[1].get("groups"),
    "ro_post": ro_post[0],
    "adm_get": adm_get[0], "adm_groups": adm_get[1].get("groups"),
    "adm_post": adm_post[0], "resets": adm_post[1].get("resets_executed")
}))
PY""").strip()
        c3d = json.loads(c3)
        if c3d["ro_get"] == 200 and c3d["ro_post"] == 403 and c3d["adm_get"] == 200 and c3d["adm_post"] == 200 and c3d["resets"] == 1:
            passed += 1
            lines.append(f"[PASS] Check 3: Live LDAPv3 RBAC enforced (readonly-auditor: GET=200, POST=403; netops-admin: GET=200, POST=200, resets=1).")
        else:
            lines.append(f"[FAIL] Check 3: {c3}")

        # Check 4: Instant Group Revocation via LLDAP GraphQL -> immediate 403 without Gateway restart
        rev = dexec(gw, f"""python3 - <<'PY'
import urllib.request, json
r = urllib.request.Request("http://10.187.30.10:17170/api/graphql",
    data=json.dumps({{"query": 'mutation {{ removeUserFromGroup(userId: "netops-admin", groupId: {admin_gid}) {{ ok }} }}'}}).encode(),
    headers={{"Content-Type":"application/json","Authorization": "Bearer {tok}"}})
print(urllib.request.urlopen(r, timeout=5).read().decode())
PY""").strip()
        c4 = dexec(cli, """python3 - <<'PY'
import urllib.request, urllib.error, base64, json
hdrs = {"Authorization": "Basic " + base64.b64encode(b"netops-admin:NetOpsAdmin#180").decode()}
req = urllib.request.Request("http://10.187.20.10:8080/bgp/reset", method="POST", headers=hdrs)
try:
    with urllib.request.urlopen(req, timeout=5) as r:
        print(r.status, r.read().decode())
except urllib.error.HTTPError as e:
    print(e.code, e.read().decode())
PY""").strip()
        if '"ok":true' in rev.replace(" ", "") and c4.startswith("403 "):
            passed += 1
            lines.append(f"[PASS] Check 4: Live LLDAP GraphQL removeUserFromGroup instantly revoked netops-admin -> POST /bgp/reset returned 403 Forbidden.")
        else:
            lines.append(f"[FAIL] Check 4: rev={rev} c4={c4}")

        # Check 5: Audit log & LLDAP SQLite/server proof
        audit_raw = dexec(cli, "python3 -c \"import urllib.request; print(urllib.request.urlopen('http://10.187.20.10:8080/audit', timeout=5).read().decode())\"").strip()
        audit = json.loads(audit_raw)
        (CAP_DIR / "gateway_audit.json").write_text(json.dumps(audit, indent=2))
        lldap_log = dexec(ldap, "tail -n 30 /var/log/lldap.log || true")
        (CAP_DIR / "lldap_server.log").write_text(lldap_log)
        if audit["resets_executed"] == 1 and len(audit["decisions"]) >= 7:
            passed += 1
            lines.append(f"[PASS] Check 5: Gateway audit verified ({len(audit['decisions'])} RBAC decisions logged, resets_executed=1 unchanged post-revocation).")
        else:
            lines.append(f"[FAIL] Check 5: {audit_raw}")

    finally:
        time.sleep(0.5)
        api("POST", f"/v2/projects/{pid}/links/{cap_link_id}/stop_capture")
        time.sleep(0.5)

    # Download PCAP via GNS3 capture stream / project file
    pcap_out = CAP_DIR / "lldap_identity_zone.pcap"
    with urllib.request.urlopen(f"{GNS3_SERVER}/v2/projects/{pid}/files/project-files/captures/lldap_identity_zone.pcap", timeout=30) as resp:
        pcap_out.write_bytes(resp.read())

    sz, tot, ldap_p, gql_p, wan_p = parse_pcap_stats(pcap_out)
    if sz > 1000 and ldap_p >= 20 and gql_p >= 10 and wan_p == 0:
        passed += 1
        lines.append(f"[PASS] Check 6: Live Identity Zone PCAP verified ({sz} bytes, {tot} pkts: ldap_tcp3890={ldap_p}, graphql_tcp17170={gql_p}, wan_pkts={wan_p}).")
    else:
        lines.append(f"[FAIL] Check 6: sz={sz} tot={tot} ldap_3890={ldap_p} gql_17170={gql_p} wan={wan_p}")

    lines.append(f"=== SUMMARY: {passed}/6 CHECKS PASSED ===")
    report = "\n".join(lines) + "\n"
    (CAP_DIR / "verify-output.txt").write_text(report)
    print(report, end="")
    if passed != 6:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
