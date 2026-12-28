#!/usr/bin/env python3
"""configs/submit_sbom.py — Generates CycloneDX & SPDX SBOMs with Syft and submits to Release-Gate-Hub."""
import json
import os
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

GATE_URL = os.environ.get("GATE_URL", "http://172.16.77.10:8080/api/v1/sbom/evaluate")
API_TOKEN = os.environ.get("GATE_API_TOKEN", "syft-lab-gate-token-77")


def main():
    if len(sys.argv) < 3:
        print("Usage: submit_sbom.py <release_name> <artifact_dir> [out_cdx_path] [out_spdx_path]", file=sys.stderr)
        sys.exit(2)
    release_name = sys.argv[1]
    artifact_dir = sys.argv[2]
    out_cdx = Path(sys.argv[3]) if len(sys.argv) > 3 else Path(f"/tmp/{release_name}-cyclonedx.json")
    out_spdx = Path(sys.argv[4]) if len(sys.argv) > 4 else Path(f"/tmp/{release_name}-spdx.json")

    subprocess.run(["syft", "-q", f"dir:{artifact_dir}", "-o", f"cyclonedx-json={out_cdx}"], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    subprocess.run(["syft", "-q", f"dir:{artifact_dir}", "-o", f"spdx-json={out_spdx}"], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    payload = out_cdx.read_bytes()
    req = urllib.request.Request(
        GATE_URL,
        data=payload,
        method="POST",
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {API_TOKEN}",
            "X-Release-Name": release_name,
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            code = resp.status
            body = json.loads(resp.read().decode())
    except urllib.error.HTTPError as err:
        code = err.code
        body = json.loads(err.read().decode())

    print(json.dumps({"http_status": code, "gate_response": body}, indent=2))
    sys.exit(0 if code == 200 else 1)


if __name__ == "__main__":
    main()
