#!/usr/bin/env python3
"""configs/sign_and_submit.py — Signs Release Artifacts With Cosign v3.1.7 & Submits to Prod-Verifier-Hub."""
import base64
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

GATE_URL = os.environ.get("COSIGN_GATE_URL", "http://172.16.85.10:8080")
TOKEN = os.environ.get("COSIGN_GATE_TOKEN", "CosignGateLabToken2026")
KEY_PATH = Path("/etc/cosign/cosign.key")
SIGN_CFG = Path("/etc/cosign/signing-config.json")


def post_json(path: str, payload: dict, auth: bool = True) -> tuple[int, dict]:
    data = json.dumps(payload).encode()
    headers = {"Content-Type": "application/json"}
    if auth:
        headers["Authorization"] = f"Bearer {TOKEN}"
    req = urllib.request.Request(f"{GATE_URL}{path}", data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode())


def sign_blob(artifact: Path, bundle_out: Path):
    env = os.environ.copy()
    env.setdefault("COSIGN_PASSWORD", "LabSignPass2026")
    subprocess.run(
        [
            "cosign", "sign-blob", "--yes",
            "--signing-config", str(SIGN_CFG),
            "--key", str(KEY_PATH),
            "--bundle", str(bundle_out),
            str(artifact),
        ],
        env=env,
        check=True,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def main():
    mode = sys.argv[1]
    art = Path("/tmp/release-v2.0.0.bin")
    bun = Path("/tmp/release-v2.0.0.bundle.json")
    if mode == "sign":
        art.write_text("service=payment-api\nversion=2.0.0\nbuild=reproducible-2026-12-25\n")
        sign_blob(art, bun)
        print(json.dumps({"signed": True, "bundle_bytes": bun.stat().st_size}))
    elif mode == "submit_unauth":
        code, body = post_json("/verify-release", {"release": "v2.0.0-unauth", "artifact_b64": base64.b64encode(art.read_bytes()).decode(), "bundle": json.loads(bun.read_text())}, auth=False)
        print(json.dumps({"http": code, "body": body}))
    elif mode == "submit_tampered":
        tampered = art.read_bytes() + b"\n# injected-1-byte-backdoor\n"
        code, body = post_json("/verify-release", {"release": "v2.0.0-tampered", "artifact_b64": base64.b64encode(tampered).decode(), "bundle": json.loads(bun.read_text())}, auth=True)
        print(json.dumps({"http": code, "body": body}))
    elif mode == "submit_clean":
        code, body = post_json("/verify-release", {"release": "v2.0.0-signed", "artifact_b64": base64.b64encode(art.read_bytes()).decode(), "bundle": json.loads(bun.read_text())}, auth=True)
        print(json.dumps({"http": code, "body": body}))
    elif mode == "ledger":
        req = urllib.request.Request(f"{GATE_URL}/ledger", headers={"Authorization": f"Bearer {TOKEN}"})
        with urllib.request.urlopen(req, timeout=15) as r:
            print(r.read().decode())


if __name__ == "__main__":
    main()
