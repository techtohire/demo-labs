#!/usr/bin/env python3
"""scripts/verify.py — End-to-End 6/6 Verification for sigstore/cosign v3.1.7 Supply-Chain Gate Lab."""
import json
import os
import re
import subprocess
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-cosign-supply-chain-blob-signing-gate")
DEMO_DIR = Path(__file__).resolve().parent.parent
CAP_DIR = DEMO_DIR / "captures"
CAP_DIR.mkdir(parents=True, exist_ok=True)


def api(method: str, path: str):
    req = urllib.request.Request(f"{GNS3_SERVER}{path}", method=method)
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read()
        return json.loads(raw) if raw else {}


def dexec(cid: str, cmd: str) -> tuple[int, str]:
    res = subprocess.run(["docker", "exec", cid, "sh", "-lc", cmd], capture_output=True, text=True)
    return res.returncode, (res.stdout + res.stderr).strip()


def main():
    projs = [p for p in api("GET", "/v2/projects") if p["name"] == PROJECT_NAME]
    if not projs:
        raise RuntimeError(f"Project {PROJECT_NAME} not found.")
    pid = projs[0]["project_id"]
    nodes = {n["name"]: n["properties"]["container_id"] for n in api("GET", f"/v2/projects/{pid}/nodes") if n.get("node_type") == "docker"}

    signer = nodes["Build-Signer"]
    fw = nodes["Edge-FRR-FW"]
    hub = nodes["Prod-Verifier-Hub"]
    wan = nodes["WAN-Untrusted"]

    results = []
    lines = ["=== Sigstore Cosign v3.1.7 Air-Gapped Blob Signing & Verification Gate ==="]

    def record(name: str, ok: bool, detail: str):
        results.append((name, ok, detail))
        tag = "PASS" if ok else "FAIL"
        msg = f"[{tag}] {name}: {detail}"
        lines.append(msg)
        print(msg)

    # Start live wire capture on Edge-FRR-FW eth1
    dexec(fw, "rm -f /tmp/cosign-gate.pcap && nohup tcpdump -i eth1 -s 0 -w /tmp/cosign-gate.pcap 'tcp port 8080 or host 10.85.30.10' >/dev/null 2>&1 </dev/null &")
    time.sleep(0.8)

    # T1: Edge-FRR-FW drops WAN-Untrusted :8080 & Prod-Verifier-Hub confirms ZERO private key
    rc_wan, _ = dexec(wan, "nc -z -w 2 172.16.85.10 8080")
    _, fw_drops = dexec(fw, "(iptables-nft -nvL FORWARD 2>/dev/null || iptables -nvL FORWARD) | grep DROP")
    drop_pkts = sum(int(m.group(1)) for m in re.finditer(r"^\s*(\d+)\s+\d+\s+DROP", fw_drops, re.M))
    _, health_raw = dexec(signer, "curl -sS http://172.16.85.10:8080/health")
    health = json.loads(health_raw)
    t1_ok = (rc_wan != 0) and (drop_pkts >= 1) and (health.get("pubkey_loaded") is True) and (health.get("has_private_key") is False)
    record("T1_WAN_DROPPED_AND_SPLIT_KEY_ISOLATION", t1_ok, f"wan_rc={rc_wan}, fw_drop_pkts={drop_pkts}, pubkey_loaded={health.get('pubkey_loaded')}, hub_has_privkey={health.get('has_private_key')}")

    # T2: Build-Signer signs release-v2.0.0.bin offline with Cosign v3.1.7 Sigstore bundle
    _, sign_raw = dexec(signer, "python3 /usr/local/bin/sign_and_submit.py sign")
    sign_res = json.loads(sign_raw)
    subprocess.run(["docker", "cp", f"{signer}:/tmp/release-v2.0.0.bundle.json", str(CAP_DIR / "release-v2.0.0.bundle.json")], check=True)
    t2_ok = sign_res.get("signed") is True and sign_res.get("bundle_bytes", 0) > 200
    record("T2_COSIGN_OFFLINE_ECDSA_BUNDLE_SIGNED", t2_ok, f"signed={sign_res.get('signed')}, bundle_bytes={sign_res.get('bundle_bytes')}")

    # T3: Unauthenticated submission rejected (HTTP 401) & 1-byte tampered artifact rejected (HTTP 403 DENIED)
    _, unauth_raw = dexec(signer, "python3 /usr/local/bin/sign_and_submit.py submit_unauth")
    unauth = json.loads(unauth_raw)
    _, tamp_raw = dexec(signer, "python3 /usr/local/bin/sign_and_submit.py submit_tampered")
    tamp = json.loads(tamp_raw)
    t3_ok = (unauth.get("http") == 401) and (tamp.get("http") == 403) and (tamp.get("body", {}).get("decision") == "DENIED")
    record("T3_REJECTS_UNAUTH_401_AND_TAMPERED_403", t3_ok, f"unauth_http={unauth.get('http')}, tampered_http={tamp.get('http')}, decision={tamp.get('body', {}).get('decision')}")

    # T4: Clean signed release passes Cosign cryptographic verification (HTTP 200 APPROVED + SHA-256)
    _, clean_raw = dexec(signer, "python3 /usr/local/bin/sign_and_submit.py submit_clean")
    clean = json.loads(clean_raw)
    sha = clean.get("body", {}).get("sha256", "")
    t4_ok = (clean.get("http") == 200) and (clean.get("body", {}).get("decision") == "APPROVED") and (len(sha) == 64)
    record("T4_CLEAN_SIGNED_RELEASE_APPROVED_200", t4_ok, f"http={clean.get('http')}, decision={clean.get('body', {}).get('decision')}, sha256={sha[:16]}...")

    # T5: Immutable audit ledger confirms exact 1 DENIED (tampered), 1 APPROVED (clean), 0 WAN forgeries
    _, led_raw = dexec(signer, "python3 /usr/local/bin/sign_and_submit.py ledger")
    led = json.loads(led_raw)
    (CAP_DIR / "cosign-gate-ledger.json").write_text(json.dumps(led, indent=2) + "\n")
    entries = led.get("entries", [])
    denied = sum(1 for e in entries if e.get("decision") == "DENIED")
    approved = sum(1 for e in entries if e.get("decision") == "APPROVED")
    wan_forgeries = sum(1 for e in entries if e.get("src") == "10.85.30.10")
    t5_ok = (len(entries) == 2) and (denied == 1) and (approved == 1) and (wan_forgeries == 0)
    record("T5_AUDIT_LEDGER_ZERO_WAN_FORGERY", t5_ok, f"entries={len(entries)}, denied={denied}, approved={approved}, wan_forgeries={wan_forgeries}")

    # T6: Wire PCAP proof on Edge-FRR-FW eth1 (Sigstore bundle on TCP/8080, 0 WAN packets)
    time.sleep(0.5)
    dexec(fw, "killall tcpdump 2>/dev/null || true")
    time.sleep(0.5)
    pcap_path = CAP_DIR / "cosign-gate.pcap"
    subprocess.run(["docker", "cp", f"{fw}:/tmp/cosign-gate.pcap", str(pcap_path)], check=True)
    _, tcp_pkts_s = dexec(fw, "tcpdump -nn -r /tmp/cosign-gate.pcap 'tcp port 8080' 2>/dev/null | wc -l")
    _, wan_pkts_s = dexec(fw, "tcpdump -nn -r /tmp/cosign-gate.pcap 'host 10.85.30.10' 2>/dev/null | wc -l")
    tcp_pkts = int(tcp_pkts_s.strip() or "0")
    wan_pkts = int(wan_pkts_s.strip() or "0")
    raw_pcap = pcap_path.read_bytes()
    bundle_seen = b"sigstore.bundle" in raw_pcap or b"messageSignature" in raw_pcap
    t6_ok = (len(raw_pcap) > 1500) and (tcp_pkts >= 20) and (wan_pkts == 0) and bundle_seen
    record("T6_WIRE_PCAP_SIGSTORE_BUNDLE_ZERO_WAN", t6_ok, f"pcap_bytes={len(raw_pcap)}, tcp_8080_pkts={tcp_pkts}, wan_wire_pkts={wan_pkts}, bundle_seen={bundle_seen}")

    passed = sum(1 for _, ok, _ in results if ok)
    summary = f"SUMMARY: {passed}/{len(results)} PASS"
    lines.append(summary)
    print(summary)
    (CAP_DIR / "verify-output.txt").write_text("\n".join(lines) + "\n")
    if passed != len(results):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
