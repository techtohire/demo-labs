#!/usr/bin/env python3
"""CI Pipeline Runner: validates current Git branch against main via Batfish and reports status to Gitea PR."""
import argparse, json, shutil, subprocess, sys, urllib.request
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--repo", required=True)
ap.add_argument("--pr-index", type=int, default=1)
ap.add_argument("--gitea-url", default="http://127.0.0.1:3099")
ap.add_argument("--token-file", default="/tmp/m01_gitea_token")
ap.add_argument("--require-prefix", action="append", default=None)
ap.add_argument("--json-out", default="/tmp/m01_last_gate.json")
args = ap.parse_args()

repo = Path(args.repo)
req_prefixes = args.require_prefix or ["10.50.10.0/24", "10.50.20.0/24"]
sha = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=repo, text=True).strip()
short_sha = sha[:8]

snap_root = Path("/tmp/m01_ci_snaps")
ref_dir = snap_root / "main_ref"
cand_dir = snap_root / "pr_cand"
if snap_root.exists():
    shutil.rmtree(snap_root)
(ref_dir / "configs").mkdir(parents=True)
(cand_dir / "configs").mkdir(parents=True)

# Extract main configs from git show main:...
for src, dst in [("configs/core-1.cfg", "core-1.cfg"), ("configs/border-1.cfg", "border-1.cfg"), ("configs/isp-peer.conf", "isp-peer.cfg")]:
    txt = subprocess.check_output(["git", "show", f"main:{src}"], cwd=repo, text=True)
    (ref_dir / "configs" / dst).write_text(txt)
    shutil.copy2(repo / src, cand_dir / "configs" / dst)

cmd = [
    "/tmp/batfish_venv/bin/python", "/home/superuser/downloads/anti-gravity-demos/2026-12-30-cicd-batfish-containerlab-bgp-policy-gate/scripts/validate_batfish.py",
    "--ref-snapshot", str(ref_dir),
    "--cand-snapshot", str(cand_dir),
    "--json-out", args.json_out,
]
for p in req_prefixes:
    cmd += ["--require-prefix", p]

proc = subprocess.run(cmd, text=True, capture_output=True)
print(proc.stdout, end="")
if proc.stderr:
    print(proc.stderr, file=sys.stderr, end="")

# Post commit status + PR comment to Gitea if token present
tok_p = Path(args.token_file)
if tok_p.exists():
    token = tok_p.read_text().strip()
    state = "success" if proc.returncode == 0 else "failure"
    desc = "Batfish BGP Policy Gate PASSED (0 regressions)" if proc.returncode == 0 else "BLOCKED: Batfish caught BGP outage regression!"
    def _post(path, body):
        req = urllib.request.Request(
            f"{args.gitea_url}/api/v1{path}",
            data=json.dumps(body).encode(), method="POST",
            headers={"Authorization": f"token {token}", "Content-Type": "application/json"},
        )
        urllib.request.urlopen(req, timeout=15).read()
    _post(f"/repos/netops/bgp-policy-gate/statuses/{sha}", {
        "state": state,
        "context": "ci/batfish-bgp-policy-gate",
        "description": desc,
        "target_url": f"{args.gitea_url}/netops/bgp-policy-gate/pulls/{args.pr_index}",
    })
    badge = "PASS — SAFE TO MERGE & DEPLOY" if proc.returncode == 0 else "FAIL — MERGE BLOCKED (OUTAGE PREVENTED)"
    comment = f"### Batfish CI/CD Gate (`{short_sha}`): **{badge}**\n\n```text\n{proc.stdout.strip()}\n```"
    _post(f"/repos/netops/bgp-policy-gate/issues/{args.pr_index}/comments", {"body": comment})
    print(f"[GITEA] Posted commit status={state} and PR #{args.pr_index} report for {short_sha}.")

sys.exit(proc.returncode)
