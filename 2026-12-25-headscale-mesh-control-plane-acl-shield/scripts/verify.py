#!/usr/bin/env python3
"""scripts/verify.py — 6-Test End-to-End Verification for Headscale v0.29.9 Mesh Control Plane & ACL Lab (Demo #73)."""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-headscale-mesh-control-plane-acl-shield")
DEMO_DIR = Path(__file__).resolve().parent.parent
CAP_DIR = DEMO_DIR / "captures"


def api(method: str, path: str, payload: dict | None = None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        f"{GNS3_SERVER}{path}",
        data=data,
        method=method,
        headers={"Content-Type": "application/json"} if data else {},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read()
        return json.loads(raw) if raw else {}


def dexec(cid: str, cmd: str) -> tuple[int, str]:
    res = subprocess.run(["docker", "exec", cid, "sh", "-lc", cmd], capture_output=True, text=True)
    return res.returncode, (res.stdout + res.stderr).strip()


def main():
    CAP_DIR.mkdir(parents=True, exist_ok=True)
    projs = [p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise RuntimeError(f"Project {PROJECT_NAME} not found.")
    pid = projs[0]["project_id"]
    nodes = {n["name"]: n for n in api("GET", f"/v2/projects/{pid}/nodes")}
    cids = {k: nodes[k]["properties"]["container_id"] for k in ("Corp-Admin", "Edge-FRR-FW", "Headscale-Control-Plane", "WAN-Untrusted")}

    results = []
    log_lines = ["=== Headscale v0.29.9 Zero-Trust Mesh Control Plane & ACL Shield Verification (Demo #73) ==="]

    def rec(tid: str, ok: bool, detail: str):
        tag = "PASS" if ok else "FAIL"
        line = f"[{tag}] {tid}: {detail}"
        print(line)
        log_lines.append(line)
        results.append(ok)

    # Reset FW counters
    dexec(cids["Edge-FRR-FW"], "/etc/edge-firewall.sh")

    # Start packet-buffered tcpdump on Edge-FRR-FW eth1 (Headscale :8080 + :9090 wire)
    dexec(cids["Edge-FRR-FW"], "pkill -INT tcpdump 2>/dev/null || true; rm -f /tmp/headscale-cp.pcap")
    dexec(cids["Edge-FRR-FW"], "nohup tcpdump -U -i eth1 -w /tmp/headscale-cp.pcap 'tcp port 8080 or tcp port 9090' >/dev/null 2>&1 </dev/null &")
    time.sleep(1.0)

    # TEST 1: Edge-FRR-FW drops WAN-Untrusted from internal metrics (:9090) & gRPC (:50443)
    rc_w9, _ = dexec(cids["WAN-Untrusted"], "curl -sS --max-time 2 http://172.16.75.10:9090/metrics")
    rc_wg, _ = dexec(cids["WAN-Untrusted"], "curl -sS --max-time 2 http://172.16.75.10:50443/")
    _, fw_drops = dexec(cids["Edge-FRR-FW"], "iptables-nft -L FORWARD -v -n | grep -E 'dpt:(9090|50443)' | grep DROP")
    drop_sum = sum(int(ln.split()[0]) for ln in fw_drops.splitlines() if ln.strip() and ln.split()[0].isdigit())
    t1_ok = rc_w9 != 0 and rc_wg != 0 and drop_sum >= 2
    rec("T1_EDGE_FW_ISOLATES_METRICS_AND_GRPC", t1_ok, f"wan_9090_rc={rc_w9}, wan_50443_rc={rc_wg}, fw_drop_pkts={drop_sum}")

    # TEST 2: Authorized Corp-Admin verifies /health & live Noise /key?v=130 endpoint
    rc_h, out_h = dexec(cids["Corp-Admin"], "curl -sS --max-time 3 http://172.16.75.10:8080/health")
    rc_k, out_k = dexec(cids["Corp-Admin"], "curl -sS --max-time 3 'http://172.16.75.10:8080/key?v=130'")
    t2_ok = rc_h == 0 and "pass" in out_h.lower() and rc_k == 0 and "publicKey" in out_k and "mkey:" in out_k
    rec("T2_HEADSCALE_HEALTH_AND_NOISE_KEY", t2_ok, f"health={out_h!r}, noise_key_present={'mkey:' in out_k}")

    # TEST 3: Unauthenticated WAN hits /api/v1/user -> 401; Corp-Admin with Bearer key lists netops & secops!
    _, unauth_code = dexec(cids["WAN-Untrusted"], "curl -s -o /dev/null -w '%{http_code}' http://172.16.75.10:8080/api/v1/user")
    rc_u, out_u = dexec(
        cids["Corp-Admin"],
        "KEY=$(cat /etc/headscale-api.key) && curl -sS -H \"Authorization: Bearer $KEY\" http://172.16.75.10:8080/api/v1/user",
    )
    (CAP_DIR / "headscale-users.json").write_text(out_u + "\n")
    users = []
    try:
        users = [u.get("name") for u in json.loads(out_u).get("users", [])]
    except Exception:
        pass
    t3_ok = unauth_code == "401" and rc_u == 0 and "netops" in users and "secops" in users
    rec("T3_REST_API_401_UNAUTH_AND_200_BEARER", t3_ok, f"wan_unauth_code={unauth_code}, corp_users={users}")

    # TEST 4: Corp-Admin mints ephemeral pre-auth key for netops via POST /api/v1/preauthkey
    netops_id = None
    try:
        for u in json.loads(out_u).get("users", []):
            if u.get("name") == "netops":
                netops_id = u.get("id")
    except Exception:
        pass
    rc_pk, out_pk = dexec(
        cids["Corp-Admin"],
        f"KEY=$(cat /etc/headscale-api.key) && "
        f"curl -sS -X POST -H \"Authorization: Bearer $KEY\" -H 'Content-Type: application/json' "
        f"-d '{{\"user\":\"{netops_id}\",\"reusable\":false,\"ephemeral\":true,\"expiration\":\"2027-01-01T00:00:00Z\"}}' "
        f"http://172.16.75.10:8080/api/v1/preauthkey",
    )
    pk_ok = False
    pk_prefix = ""
    try:
        pj = json.loads(out_pk).get("preAuthKey", {})
        pk_ok = bool(pj.get("key")) and pj.get("ephemeral") is True
        pk_prefix = str(pj.get("key", ""))[:12]
    except Exception:
        pass
    rec("T4_EPHEMERAL_PREAUTH_KEY_ISSUED", rc_pk == 0 and pk_ok, f"netops_id={netops_id}, ephemeral={pk_ok}, key_prefix={pk_prefix!r}")

    # TEST 5: Live HuJSON ACL policy verified via GET /api/v1/policy + Prometheus :9090/metrics live!
    rc_pol, out_pol = dexec(
        cids["Corp-Admin"],
        "KEY=$(cat /etc/headscale-api.key) && curl -sS -H \"Authorization: Bearer $KEY\" http://172.16.75.10:8080/api/v1/policy",
    )
    (CAP_DIR / "headscale-policy.json").write_text(out_pol + "\n")
    rc_met, out_met = dexec(cids["Corp-Admin"], "curl -sS --max-time 3 http://172.16.75.10:9090/metrics | grep -c '^headscale_'")
    met_cnt = int(out_met.strip()) if out_met.strip().isdigit() else 0
    t5_ok = rc_pol == 0 and "tag:netops" in out_pol and "tag:routers:22" in out_pol and rc_met == 0 and met_cnt >= 5
    rec("T5_HUJSON_ACL_AND_PROMETHEUS_METRICS", t5_ok, f"acl_tags_present={'tag:routers:22' in out_pol}, headscale_metrics={met_cnt}")

    # TEST 6: Flush & inspect live TCP/8080+9090 wire PCAP on Edge-FRR-FW eth1
    time.sleep(1.0)
    dexec(cids["Edge-FRR-FW"], "pkill -INT tcpdump 2>/dev/null || true")
    time.sleep(0.5)
    pcap_local = CAP_DIR / "headscale-control-plane.pcap"
    subprocess.run(["docker", "cp", f"{cids['Edge-FRR-FW']}:/tmp/headscale-cp.pcap", str(pcap_local)], check=True)
    _, pcap_cnt_str = dexec(cids["Edge-FRR-FW"], "tcpdump -nn -r /tmp/headscale-cp.pcap 2>/dev/null | wc -l")
    pcap_pkts = int(pcap_cnt_str.strip()) if pcap_cnt_str.strip().isdigit() else 0
    pcap_bytes = pcap_local.stat().st_size if pcap_local.exists() else 0
    t6_ok = pcap_pkts >= 40 and pcap_bytes > 5000
    rec("T6_WIRE_PCAP_CONTROL_PLANE_CAPTURED", t6_ok, f"pcap={pcap_local.name}, bytes={pcap_bytes}, pkts={pcap_pkts}")

    passed = sum(results)
    total = len(results)
    summary = f"=== SUMMARY: {passed}/{total} TESTS PASSED ==="
    print(summary)
    log_lines.append(summary)
    (CAP_DIR / "verify-output.txt").write_text("\n".join(log_lines) + "\n")
    sys.exit(0 if passed == total else 1)


if __name__ == "__main__":
    main()
