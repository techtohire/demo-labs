#!/usr/bin/env python3
"""scripts/verify.py — 6-Test End-to-End Verification for SOPS v3.13.3 + Age v1.4.0 GitOps Secrets Lab (Demo #71)."""
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

GNS3_SERVER = os.environ.get("GNS3_SERVER", "http://127.0.0.1:3080").rstrip("/")
PROJECT_NAME = os.environ.get("GNS3_PROJECT", "ag-demo-sops-age-gitops-secrets-encryption-pipeline")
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
    cids = {k: nodes[k]["properties"]["container_id"] for k in ("Dev-Workstation", "Edge-FRR-FW", "GitOps-Artifact-Hub", "Prod-Deployer")}

    results = []
    log_lines = ["=== SOPS v3.13.3 + Age v1.4.0 Zero-Cleartext GitOps Secrets Verification (Demo #71) ==="]

    def rec(tid: str, ok: bool, detail: str):
        tag = "PASS" if ok else "FAIL"
        line = f"[{tag}] {tid}: {detail}"
        print(line)
        log_lines.append(line)
        results.append(ok)

    # Reset FW counters
    dexec(cids["Edge-FRR-FW"], "/etc/edge-firewall.sh")

    # Start packet-buffered tcpdump on Edge-FRR-FW eth1 (GitOps Hub HTTP :8080 wire)
    dexec(cids["Edge-FRR-FW"], "pkill -INT tcpdump 2>/dev/null || true; rm -f /tmp/sops-gitops.pcap")
    dexec(cids["Edge-FRR-FW"], "nohup tcpdump -U -i eth1 -w /tmp/sops-gitops.pcap tcp port 8080 >/dev/null 2>&1 </dev/null &")
    time.sleep(1.0)

    # TEST 1: Edge-FRR-FW enforces separation of duties (Dev-Workstation CANNOT reach Prod-Deployer 10.73.30.10!)
    rc_sep, _ = dexec(cids["Dev-Workstation"], "curl -sS --max-time 2 http://10.73.30.10:8080/ || true")
    _, fw_cnt = dexec(cids["Edge-FRR-FW"], "iptables-nft -L FORWARD -v -n | grep '10.73.30.10' | grep DROP | head -n1")
    drop_pkts = int(fw_cnt.split()[0]) if fw_cnt and fw_cnt.split()[0].isdigit() else 0
    t1_ok = drop_pkts >= 1
    rec("T1_EDGE_FW_SEPARATION_OF_DUTIES", t1_ok, f"dev_to_prod_drop_pkts={drop_pkts}, rule='{fw_cnt}'")

    # TEST 2: Dev-Workstation encrypts secrets using ONLY public Age key (zero cleartext; Dev itself CANNOT decrypt!)
    rc_enc, _ = dexec(
        cids["Dev-Workstation"],
        "PUB=$(cat /etc/sops/age.pub) && "
        "sops --encrypt --age \"$PUB\" --encrypted-regex '^(router_bgp_md5|api_bearer_token|db_backup_pass)$' "
        "/tmp/secrets-plain.yaml > /tmp/secrets.enc.yaml",
    )
    _, enc_yaml = dexec(cids["Dev-Workstation"], "cat /tmp/secrets.enc.yaml")
    (CAP_DIR / "secrets.enc.yaml").write_text(enc_yaml + "\n")
    rc_dev_dec, _ = dexec(cids["Dev-Workstation"], "sops --decrypt /tmp/secrets.enc.yaml")
    no_clear = (
        "SOPS_BGP_MD5_SECRET_71" not in enc_yaml
        and "SOPS_API_TOKEN_71" not in enc_yaml
        and "SOPS_DB_PASSWORD_71" not in enc_yaml
    )
    has_enc = "ENC[AES256_GCM," in enc_yaml and "env: prod-core" in enc_yaml and "router_asn: 65171" in enc_yaml
    t2_ok = rc_enc == 0 and no_clear and has_enc and rc_dev_dec != 0
    rec("T2_SOPS_AGE_ENCRYPT_DEV_CANNOT_DECRYPT", t2_ok, f"enc_rc={rc_enc}, zero_cleartext={no_clear}, readable_meta={has_enc}, dev_decrypt_rc={rc_dev_dec}")

    # TEST 3: Dev pushes ciphertext-only secrets.enc.yaml to GitOps-Artifact-Hub (:8080)
    rc_push, out_push = dexec(
        cids["Dev-Workstation"],
        "curl -sS --max-time 5 -X POST --data-binary @/tmp/secrets.enc.yaml http://172.16.73.10:8080/secrets.enc.yaml",
    )
    _, hub_raw = dexec(cids["GitOps-Artifact-Hub"], "cat /tmp/gitops-store/secrets.enc.yaml")
    hub_clean = ("ENC[AES256_GCM," in hub_raw) and ("SOPS_BGP_MD5_SECRET_71" not in hub_raw) and ("SOPS_API_TOKEN_71" not in hub_raw)
    t3_ok = rc_push == 0 and '"stored":"secrets.enc.yaml"' in out_push and hub_clean
    rec("T3_GITOPS_HUB_STORES_CIPHERTEXT_ONLY", t3_ok, f"push_resp={out_push}, hub_ciphertext_only={hub_clean}")

    # TEST 4: Prod-Deployer pulls secrets.enc.yaml & decrypts cleanly with its isolated private Age key
    rc_pull, _ = dexec(cids["Prod-Deployer"], "curl -fsSL --max-time 5 http://172.16.73.10:8080/secrets.enc.yaml -o /tmp/pulled.enc.yaml")
    rc_dec, dec_out = dexec(cids["Prod-Deployer"], "SOPS_AGE_KEY_FILE=/etc/sops/age.key sops --decrypt /tmp/pulled.enc.yaml")
    t4_ok = (
        rc_pull == 0
        and rc_dec == 0
        and "SOPS_BGP_MD5_SECRET_71" in dec_out
        and "SOPS_API_TOKEN_71" in dec_out
        and "SOPS_DB_PASSWORD_71" in dec_out
    )
    rec("T4_PROD_DEPLOYER_DECRYPTS_SECRETS", t4_ok, f"pull_rc={rc_pull}, dec_rc={rc_dec}, all_3_secrets_recovered={t4_ok}")

    # TEST 5: Tampering even a plaintext metadata field (router_asn: 65171 -> 65999) triggers SOPS MAC failure!
    dexec(cids["Prod-Deployer"], "sed 's/router_asn: 65171/router_asn: 65999/' /tmp/pulled.enc.yaml > /tmp/tampered.enc.yaml")
    rc_tamp, out_tamp = dexec(cids["Prod-Deployer"], "SOPS_AGE_KEY_FILE=/etc/sops/age.key sops --decrypt /tmp/tampered.enc.yaml")
    t5_ok = rc_tamp != 0 and ("MAC" in out_tamp or "mac" in out_tamp.lower())
    rec("T5_SOPS_MAC_BLOCKS_TAMPERED_YAML", t5_ok, f"tamper_rc={rc_tamp}, detail={out_tamp.splitlines()[-1][:90] if out_tamp else ''!r}")

    # TEST 6: Flush & audit live wire PCAP on Edge-FRR-FW eth1 — ZERO cleartext secrets even over plaintext HTTP :8080!
    time.sleep(1.0)
    dexec(cids["Edge-FRR-FW"], "pkill -INT tcpdump 2>/dev/null || true")
    time.sleep(0.5)
    pcap_local = CAP_DIR / "sops-gitops-pipeline.pcap"
    subprocess.run(["docker", "cp", f"{cids['Edge-FRR-FW']}:/tmp/sops-gitops.pcap", str(pcap_local)], check=True)
    _, pcap_cnt_str = dexec(cids["Edge-FRR-FW"], "tcpdump -nn -r /tmp/sops-gitops.pcap 2>/dev/null | wc -l")
    pcap_pkts = int(pcap_cnt_str.strip()) if pcap_cnt_str.strip().isdigit() else 0
    pcap_bytes = pcap_local.stat().st_size if pcap_local.exists() else 0
    raw_pcap = pcap_local.read_bytes()
    secret_leak = any(s in raw_pcap for s in (b"SOPS_BGP_MD5_SECRET_71", b"SOPS_API_TOKEN_71", b"SOPS_DB_PASSWORD_71"))
    t6_ok = pcap_pkts >= 18 and pcap_bytes > 2000 and not secret_leak
    rec("T6_WIRE_PCAP_ZERO_CLEARTEXT_SECRETS", t6_ok, f"pcap={pcap_local.name}, bytes={pcap_bytes}, tcp_8080_pkts={pcap_pkts}, cleartext_secret_leak={secret_leak}")

    passed = sum(results)
    total = len(results)
    summary = f"=== SUMMARY: {passed}/{total} TESTS PASSED ==="
    print(summary)
    log_lines.append(summary)
    (CAP_DIR / "verify-output.txt").write_text("\n".join(log_lines) + "\n")
    sys.exit(0 if passed == total else 1)


if __name__ == "__main__":
    main()
