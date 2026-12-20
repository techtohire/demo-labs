#!/usr/bin/env python3
import json, os, pathlib, sys, urllib.request

BT = chr(96)
lint = json.loads(pathlib.Path(".preflight_lint.json").read_text()) if pathlib.Path(".preflight_lint.json").exists() else {"ok": False, "findings": []}
gns3 = json.loads(pathlib.Path(".preflight_gns3.json").read_text()) if pathlib.Path(".preflight_gns3.json").exists() else {"ok": False, "checks": [], "routes_by_router": {}}

pr_num = os.environ.get("CI_COMMIT_PULL_REQUEST", "")
pr_title = os.environ.get("CI_COMMIT_PULL_REQUEST_TITLE") or os.environ.get("CI_COMMIT_MESSAGE", "").splitlines()[0]
commit_sha = os.environ.get("CI_COMMIT_SHA", "")[:10]

cfg_snapshot = []
for p in sorted(pathlib.Path("configs").glob("*.conf")):
    cfg_snapshot.append(f"=== {p.name} ===\n" + p.read_text(encoding="utf-8"))
diff_out = "\n".join(cfg_snapshot)

payload = {
    "pr_number": pr_num or "0",
    "pr_title": pr_title,
    "commit_sha": commit_sha,
    "lint_ok": lint["ok"],
    "lint_findings": lint.get("findings", []),
    "gns3_ok": gns3["ok"],
    "gns3_checks": gns3.get("checks", []),
    "gns3_routes": gns3.get("routes_by_router", {}),
    "diff": diff_out,
}

req = urllib.request.Request(
    "http://127.0.0.1:8190/qwen/review",
    data=json.dumps(payload).encode("utf-8"),
    headers={"Content-Type": "application/json"},
    method="POST",
)
with urllib.request.urlopen(req, timeout=120) as r:
    res = json.loads(r.read().decode("utf-8"))

rev = res["review"]
print("============================================================")
print(" STEP 3: LOCAL QWEN4-35B-A3B PRE-FLIGHT RISK REVIEW")
print("============================================================")
print(f"Model      : {res['model']}")
print(f"Verdict    : {rev['verdict']}  (Risk Score: {rev['risk_score']}/100)")
print(f"Summary    : {rev['summary']}")
if rev.get("findings"):
    print("Findings:")
    for f in rev["findings"]:
        print(f"  - [{f.get('severity')}] {f.get('router')}: {f.get('issue')} ({f.get('evidence')})")
if rev.get("remediation"):
    print("Remediation:")
    for step in rev["remediation"]:
        print(f"  * {step}")

if pr_num and pr_num.isdigit() and int(pr_num) > 0:
    badge = "APPROVE — Safe to Merge" if (rev["verdict"] == "APPROVE" and lint["ok"] and gns3["ok"]) else "BLOCK — Pre-Flight Gate Failed"
    fc = lint.get("finding_count", len(lint.get("findings", [])))
    lines = [
        f"### Automated BGP/OSPF Pre-Flight Gate: **{badge}**",
        "",
        f"- **Commit:** {BT}{commit_sha}{BT}",
        f"- **Static Policy Lint:** {'PASS (0 findings)' if lint['ok'] else f'FAIL ({fc} findings)'}",
        f"- **Live GNS3 FRR Verification:** {'PASS' if gns3['ok'] else 'FAIL (auto-rolled back to baseline)'}",
        f"- **Local Qwen4-35B-A3B Verdict:** {BT}{rev['verdict']}{BT} (Risk Score: {BT}{rev['risk_score']}/100{BT})",
        "",
        f"**Summary:** {rev['summary']}",
    ]
    if rev.get("findings"):
        lines.append("")
        lines.append("#### Findings")
        for f in rev["findings"]:
            lines.append(f"- **[{f.get('severity')}] {BT}{f.get('router')}{BT}:** {f.get('issue')} — _{f.get('evidence')}_")
    if rev.get("remediation"):
        lines.append("")
        lines.append("#### Recommended Remediation")
        for step in rev["remediation"]:
            lines.append(f"1. {step}")
    if rev.get("grounded_evidence"):
        lines.append("")
        lines.append("#### Grounded GNS3 Evidence")
        for ev in rev["grounded_evidence"][:6]:
            lines.append(f"- {ev}")

    creq = urllib.request.Request(
        "http://127.0.0.1:8190/gitea/comment",
        data=json.dumps({"repo": "netops/bgp-ospf-configs", "pr_number": int(pr_num), "body": "\n".join(lines)}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(creq, timeout=15) as cr:
        cres = json.loads(cr.read().decode("utf-8"))
    print(f"Posted review comment to Gitea PR #{pr_num} (comment_id={cres.get('comment_id')})")

gate_pass = bool(lint["ok"] and gns3["ok"] and rev["verdict"] == "APPROVE")
sys.exit(0 if gate_pass else 1)
