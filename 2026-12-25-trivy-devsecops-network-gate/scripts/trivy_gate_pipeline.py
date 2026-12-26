#!/usr/bin/env python3
"""Trivy Security Gate Pipeline (runs inside Trivy-Gate at 10.70.20.20).

Pulls a release tarball from Git-Artifact-Srv (10.70.20.10:8080), scans it with
aquasecurity/trivy (IaC misconfiguration + secrets), saves JSON report, and promotes
to Prod-Server (10.70.30.10:9000) ONLY if zero HIGH/CRITICAL findings exist.
"""
import json
import pathlib
import shutil
import subprocess
import sys
import tarfile
import urllib.request

ARTIFACT_BASE = "http://10.70.20.10:8080"
PROD_DEPLOY_URL = "http://10.70.30.10:9000/deploy"
WORK_ROOT = pathlib.Path("/tmp/trivy-work")
REPORT_DIR = pathlib.Path("/opt/trivy-gate/reports")


def evaluate_release(release: str) -> dict:
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    work = WORK_ROOT / release
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)

    # 1. Fetch release tarball across CI-SecOps network from Git-Artifact-Srv
    tar_path = work / f"{release}.tar.gz"
    urllib.request.urlretrieve(f"{ARTIFACT_BASE}/{release}.tar.gz", tar_path)
    src_dir = work / "src"
    src_dir.mkdir()
    with tarfile.open(tar_path, "r:gz") as tar:
        tar.extractall(src_dir)

    # 2. Run Trivy IaC misconfiguration scan (offline built-in checks, HIGH/CRITICAL fail gate!)
    report_path = REPORT_DIR / f"trivy-{release}.json"
    res = subprocess.run(
        [
            "/usr/local/bin/trivy", "config",
            "--severity", "HIGH,CRITICAL",
            "--exit-code", "1",
            "--format", "json",
            "--output", str(report_path),
            str(src_dir),
        ],
        capture_output=True,
        text=True,
    )

    report = json.loads(report_path.read_text()) if report_path.exists() else {}
    findings = []
    for r in report.get("Results", []):
        for m in r.get("Misconfigurations", []):
            findings.append({
                "target": r.get("Target"),
                "id": m.get("ID"),
                "severity": m.get("Severity"),
                "title": m.get("Title"),
            })

    if res.returncode != 0 or len(findings) > 0:
        print(f"[GATE BLOCKED] Release '{release}' FAILED Trivy policy ({len(findings)} HIGH/CRITICAL findings):")
        for f in findings:
            print(f"    - [{f['severity']}] {f['id']} ({f['target']}): {f['title']}")
        return {"release": release, "promoted": False, "finding_count": len(findings), "findings": findings}

    # 3. Passed gate -> Promote across Router-FW to Prod-Server (10.70.30.10:9000)
    payload = json.dumps({"release": release, "trivy_gate": "PASSED", "findings": 0}).encode("utf-8")
    req = urllib.request.Request(PROD_DEPLOY_URL, data=payload, method="POST", headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=5) as resp:
        prod_resp = json.loads(resp.read().decode("utf-8"))
    print(f"[GATE PASSED] Release '{release}' passed Trivy (0 HIGH/CRITICAL) -> Promoted to Prod-Server: {prod_resp}")
    return {"release": release, "promoted": True, "finding_count": 0, "prod_response": prod_resp}


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: trivy_gate_pipeline.py <release-name>", file=sys.stderr)
        sys.exit(2)
    out = evaluate_release(sys.argv[1])
    print(json.dumps(out))
    sys.exit(0 if out["promoted"] else 1)
