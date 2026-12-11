"""Run mjha-arya/DOC-foundry scenarios offline in WSL:
  S1: Blue-vs-Red self-repair Sigma proof loop on fixtures/certutil_t1105.json (no approval -> deploy gated)
  S2: Human-in-the-loop approval (--approve alice) -> gated deploy succeeds + SHA256 reproducibility hash check
  S3: Deterministic engine + proof + workflow test suite (--evals)
"""
import json
import os
import subprocess
import time
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
EVIDENCE_PATH = BASE / "evidence" / "01-doc-foundry-scenarios.json"
SRC_DIR = "/tmp/docfoundry-src"
PY_BIN = os.path.expanduser("~/remake-docfoundry-venv/bin/python")


def run_cmd(args: list, timeout: int = 120) -> dict:
    t0 = time.time()
    p = subprocess.run(
        [PY_BIN, "src/run.py"] + args,
        cwd=SRC_DIR, capture_output=True, text=True, timeout=timeout,
    )
    return {
        "args": args,
        "returncode": p.returncode,
        "elapsed_seconds": round(time.time() - t0, 2),
        "stdout": p.stdout[-3000:],
        "stderr": p.stderr[-800:],
    }


def latest_bundle() -> dict:
    out_root = Path(SRC_DIR) / "Outputs"
    if not out_root.exists():
        return {}
    dirs = sorted([d for d in out_root.iterdir() if d.is_dir()], key=lambda d: d.stat().st_mtime, reverse=True)
    if not dirs:
        return {}
    d = dirs[0]
    proof_p = d / "proof.json"
    rule_p = d / "rule.yml"
    rep_p = d / "report.md"
    proof = json.loads(proof_p.read_text(encoding="utf-8")) if proof_p.exists() else {}
    return {
        "bundle_dir": d.name,
        "files": sorted(x.name for x in d.iterdir() if x.is_file()),
        "rule_yml_chars": len(rule_p.read_text(encoding="utf-8")) if rule_p.exists() else 0,
        "rule_yml_excerpt": rule_p.read_text(encoding="utf-8")[:1000] if rule_p.exists() else "",
        "report_md_chars": len(rep_p.read_text(encoding="utf-8")) if rep_p.exists() else 0,
        "proof_summary": {
            k: proof.get(k) for k in [
                "coverage_label", "verdict", "reproducibility_hash", "rounds",
                "false_positives", "false_negatives", "deployment_status", "approved_by",
                "fp_count", "fn_count", "recall", "precision"
            ] if k in proof
        },
        "proof_keys": sorted(list(proof.keys()))[:25],
    }


def main():
    s1 = run_cmd(["--threat", "fixtures/certutil_t1105.json", "--max-rounds", "3"])
    s1["bundle"] = latest_bundle()

    s2 = run_cmd(["--threat", "fixtures/certutil_t1105.json", "--max-rounds", "3", "--approve", "alice"])
    s2["bundle"] = latest_bundle()

    s3 = run_cmd(["--evals"], timeout=180)

    ev = {
        "tool": "Detection-as-Code Foundry (mjha-arya/DOC-foundry)",
        "upstream_url": "https://github.com/mjha-arya/DOC-foundry",
        "upstream_commit": "35c79340005484daf7511f12aa6ff29a65364d72",
        "mode": "100% offline deterministic fixture + referee engine (zero cloud API keys)",
        "scenario_1_unapproved_proof": s1,
        "scenario_2_approved_deploy": s2,
        "scenario_3_evals_suite": s3,
    }
    EVIDENCE_PATH.parent.mkdir(parents=True, exist_ok=True)
    EVIDENCE_PATH.write_text(json.dumps(ev, indent=2), encoding="utf-8")
    print("Wrote", EVIDENCE_PATH)
    print("S1 rc:", s1["returncode"], "elapsed:", s1["elapsed_seconds"], "bundle:", s1["bundle"].get("bundle_dir"), "proof_keys:", s1["bundle"].get("proof_keys")[:8])
    print("S2 rc:", s2["returncode"], "elapsed:", s2["elapsed_seconds"], "proof_summary:", s2["bundle"].get("proof_summary"))
    print("S3 rc:", s3["returncode"], "elapsed:", s3["elapsed_seconds"])


if __name__ == "__main__":
    main()
