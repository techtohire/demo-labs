#!/usr/bin/env python3
import base64, configparser, glob, json, os, re, subprocess, sys, urllib.request

BASE = os.path.expanduser("~/woodpecker-gitea-bgp-ospf-preflight-qwen")
env = dict(ln.strip().split("=", 1) for ln in open(os.path.join(BASE, ".env")) if "=" in ln)
meta = json.load(open(os.path.join(BASE, "gns3_meta.json")))
GTOK, WTOK, RID = env["GITEA_TOKEN"], env["WOODPECKER_TOKEN"], env["WOODPECKER_REPO_ID"]

checks = []
def chk(group, name, ok, detail=""):
    checks.append({"group": group, "name": name, "ok": bool(ok), "detail": str(detail)})

def gapi(path):
    req = urllib.request.Request(f"http://127.0.0.1:3100/api/v1/{path}", headers={"Authorization": f"token {GTOK}"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read().decode())

def wapi(path):
    req = urllib.request.Request(f"http://127.0.0.1:8100/api/{path}", headers={"Authorization": f"Bearer {WTOK}"})
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read().decode())

def gns3_api(path):
    cfg = configparser.ConfigParser()
    cfg.read(os.path.expanduser("~/.config/GNS3/2.2/gns3_server.conf"))
    u, p = cfg.get("Server", "user", fallback=""), cfg.get("Server", "password", fallback="")
    hdr = {"Authorization": "Basic " + base64.b64encode(f"{u}:{p}".encode()).decode()} if u and p else {}
    req = urllib.request.Request(f"http://127.0.0.1:3080/v2/{path}", headers=hdr)
    with urllib.request.urlopen(req, timeout=15) as r:
        return json.loads(r.read().decode())

def vty(name, cmd):
    cid = meta["nodes"][name]["container_id"]
    return subprocess.run(["docker", "exec", cid, "vtysh", "-c", cmd], capture_output=True, text=True, check=True).stdout

# 1. GNS3 Project & Topology Checks (7 checks)
proj = gns3_api(f"projects/{meta['project_id']}")
chk("gns3", "Project opened", proj.get("status") == "opened", proj.get("status"))
chk("gns3", "show_interface_labels enabled", proj.get("show_interface_labels") is True, proj.get("show_interface_labels"))
nodes = gns3_api(f"projects/{meta['project_id']}/nodes")
chk("gns3", "3 FRR router nodes running", len(nodes) == 3 and all(n["status"] == "started" for n in nodes), [(n["name"], n["status"]) for n in nodes])
links = gns3_api(f"projects/{meta['project_id']}/links")
chk("gns3", "2 real GNS3 links present", len(links) == 2, len(links))
for rtr in ["core-r1", "edge-r2", "peer-r3"]:
    ver = vty(rtr, "show version")
    chk("gns3", f"{rtr} real FRR 8.4.4 daemon", "FRRouting 8.4.4" in ver, ver.splitlines()[0] if ver else "")

# 2. Live OSPF + iBGP + eBGP Control Plane Checks (15 checks)
c1_ospf = vty("core-r1", "show ip ospf neighbor")
e2_ospf = vty("edge-r2", "show ip ospf neighbor")
chk("routing", "core-r1 OSPF Full with 10.255.0.2", "10.255.0.2" in c1_ospf and "Full/" in c1_ospf)
chk("routing", "edge-r2 OSPF Full with 10.255.0.1", "10.255.0.1" in e2_ospf and "Full/" in e2_ospf)

def parse_bgp(txt):
    out = {}
    for ln in txt.splitlines():
        m = re.match(r"^\s*(\d+\.\d+\.\d+\.\d+)\s+4\s+(\d+)\s+\d+\s+\d+\s+\d+\s+\d+\s+\d+\s+\S+\s+(\S+)", ln)
        if m:
            out[m.group(1)] = (int(m.group(2)), m.group(3).isdigit(), int(m.group(3)) if m.group(3).isdigit() else 0)
    return out

c1_bgp = parse_bgp(vty("core-r1", "show bgp ipv4 unicast summary"))
e2_bgp = parse_bgp(vty("edge-r2", "show bgp ipv4 unicast summary"))
p3_bgp = parse_bgp(vty("peer-r3", "show bgp ipv4 unicast summary"))
chk("routing", "core-r1 iBGP Established 10.255.0.2 (AS 65100)", c1_bgp.get("10.255.0.2", (0, False, 0))[1])
chk("routing", "edge-r2 iBGP Established 10.255.0.1 (AS 65100)", e2_bgp.get("10.255.0.1", (0, False, 0))[1])
chk("routing", "edge-r2 eBGP Established 10.20.23.2 (AS 65200)", e2_bgp.get("10.20.23.2", (0, False, 0))[0] == 65200 and e2_bgp.get("10.20.23.2", (0, False, 0))[1])
chk("routing", "peer-r3 eBGP Established 10.20.23.1 (AS 65100)", p3_bgp.get("10.20.23.1", (0, False, 0))[0] == 65100 and p3_bgp.get("10.20.23.1", (0, False, 0))[1])

c1_rt = sorted(set(re.findall(r"B>\*?\s+(\d+\.\d+\.\d+\.\d+/\d+)", vty("core-r1", "show ip route bgp"))))
e2_rt = sorted(set(re.findall(r"B>\*?\s+(\d+\.\d+\.\d+\.\d+/\d+)", vty("edge-r2", "show ip route bgp"))))
p3_rt = sorted(set(re.findall(r"B>\*?\s+(\d+\.\d+\.\d+\.\d+/\d+)", vty("peer-r3", "show ip route bgp"))))
chk("routing", "core-r1 learned 10.200.0.0/24 via BGP", "10.200.0.0/24" in c1_rt, c1_rt)
for pfx in ["10.100.1.0/24", "10.100.2.0/24", "10.100.3.0/24"]:
    chk("routing", f"edge-r2 learned {pfx} via iBGP", pfx in e2_rt, e2_rt)
    chk("routing", f"peer-r3 learned {pfx} via filtered eBGP", pfx in p3_rt, p3_rt)
chk("routing", "peer-r3 no leaked underlay 10.10.12.0/30", "10.10.12.0/30" not in p3_rt, p3_rt)
chk("routing", "peer-r3 no leaked default 0.0.0.0/0", "0.0.0.0/0" not in p3_rt, p3_rt)

# 3. Gitea Repo, PRs, Webhooks & Review Comments (9 checks)
repo = gapi("repos/netops/bgp-ospf-configs")
chk("gitea", "Repository netops/bgp-ospf-configs exists", repo.get("full_name") == "netops/bgp-ospf-configs")
hooks = gapi("repos/netops/bgp-ospf-configs/hooks")
chk("gitea", "Woodpecker webhook active in Gitea", any(h.get("active") and "8100" in str(h.get("config", {})) for h in hooks), len(hooks))
pr1 = gapi("repos/netops/bgp-ospf-configs/pulls/1")
pr2 = gapi("repos/netops/bgp-ospf-configs/pulls/2")
chk("gitea", "PR #1 merged cleanly", pr1.get("merged") is True, pr1.get("state"))
chk("gitea", "PR #2 merged cleanly after fix", pr2.get("merged") is True, pr2.get("state"))
pr2_commits = gapi("repos/netops/bgp-ospf-configs/pulls/2/commits")
chk("gitea", "PR #2 has broken + fix commits (>=2)", len(pr2_commits) >= 2, len(pr2_commits))
pr1_cmts = gapi("repos/netops/bgp-ospf-configs/issues/1/comments")
pr2_cmts = gapi("repos/netops/bgp-ospf-configs/issues/2/comments")
chk("gitea", "PR #1 has Qwen APPROVE comment", any("APPROVE" in c["body"] and "Qwen4-35B-A3B" in c["body"] for c in pr1_cmts), len(pr1_cmts))
chk("gitea", "PR #2 has Qwen BLOCK comment", any("BLOCK" in c["body"] and "Qwen4-35B-A3B" in c["body"] for c in pr2_cmts), len(pr2_cmts))
chk("gitea", "PR #2 has Qwen APPROVE comment after fix", any("APPROVE" in c["body"] and "Qwen4-35B-A3B" in c["body"] for c in pr2_cmts), len(pr2_cmts))
chk("gitea", "PR #2 BLOCK precedes APPROVE chronologically", len(pr2_cmts) >= 2 and "BLOCK" in pr2_cmts[0]["body"] and "APPROVE" in pr2_cmts[-1]["body"])

# 4. Woodpecker CI Pipeline History Checks (7 checks)
wp_repo = wapi(f"repos/{RID}")
chk("woodpecker", "Woodpecker repo active & PR enabled", wp_repo.get("active") is True and wp_repo.get("allow_pr") is True)
pipes = {p["number"]: p for p in wapi(f"repos/{RID}/pipelines")}
chk("woodpecker", "Pipeline #5 (PR #1 green) succeeded", pipes.get(5, {}).get("status") == "success")
chk("woodpecker", "Pipeline #7 (PR #1 merge to main) succeeded", pipes.get(7, {}).get("status") == "success")
chk("woodpecker", "Pipeline #11 (PR #2 broken) failed & blocked", pipes.get(11, {}).get("status") == "failure")
chk("woodpecker", "Pipeline #16 (PR #2 fix) succeeded", pipes.get(16, {}).get("status") == "success")
chk("woodpecker", "Pipeline #17 (PR #2 merge to main) succeeded", pipes.get(17, {}).get("status") == "success")
p11 = wapi(f"repos/{RID}/pipelines/11")
p11_steps = {c["name"]: c["state"] for wf in p11.get("workflows", []) for c in wf.get("children", [])}
chk("woodpecker", "Pipeline #11 failed all 3 pre-flight gates", p11_steps.get("syntax-policy-lint") == "failure" and p11_steps.get("gns3-live-preflight") == "failure" and p11_steps.get("qwen-preflight-review") == "failure", p11_steps)

# 5. Qwen4-35B-A3B Grounding & Negative Tamper Checks (8 checks)
arts = [json.load(open(f)) for f in sorted(glob.glob(os.path.join(BASE, "artifacts", "qwen_pr*.json")))]
def validate_qwen_art(a):
    rev = a["review"]
    expected_v = "APPROVE" if (a["lint_ok"] and a["gns3_ok"]) else "BLOCK"
    if rev.get("verdict") != expected_v:
        return False, f"verdict {rev.get('verdict')} != {expected_v}"
    rs = rev.get("risk_score")
    if not isinstance(rs, int) or (expected_v == "APPROVE" and rs > 25) or (expected_v == "BLOCK" and rs < 70):
        return False, f"risk_score {rs} out of bounds for {expected_v}"
    if not isinstance(rev.get("summary"), str) or len(rev["summary"]) < 20:
        return False, "summary too short"
    # No invented ASNs outside 65100, 65200, 65299
    blob = json.dumps(rev)
    for asn in re.findall(r"\b65\d{3}\b", blob):
        if asn not in ("65100", "65200", "65299"):
            return False, f"invented ASN {asn}"
    return True, "ok"

pr1_arts = [a for a in arts if str(a["pr_number"]) == "1"]
pr2_block_arts = [a for a in arts if str(a["pr_number"]) == "2" and not a["lint_ok"]]
pr2_pass_arts = [a for a in arts if str(a["pr_number"]) == "2" and a["lint_ok"] and a["gns3_ok"]]
chk("qwen", "PR #1 Qwen APPROVE artifact grounded", bool(pr1_arts) and validate_qwen_art(pr1_arts[-1])[0], validate_qwen_art(pr1_arts[-1])[1] if pr1_arts else "missing")
chk("qwen", "PR #2 Qwen BLOCK artifact grounded", bool(pr2_block_arts) and validate_qwen_art(pr2_block_arts[-1])[0], validate_qwen_art(pr2_block_arts[-1])[1] if pr2_block_arts else "missing")
chk("qwen", "PR #2 Qwen APPROVE (after fix) artifact grounded", bool(pr2_pass_arts) and validate_qwen_art(pr2_pass_arts[-1])[0], validate_qwen_art(pr2_pass_arts[-1])[1] if pr2_pass_arts else "missing")
chk("qwen", "All saved Qwen artifacts use qwen4-35b-a3b", all(a.get("model") == "qwen4-35b-a3b" for a in arts) and len(arts) >= 5, len(arts))

# 4 Negative tamper tests
neg1 = json.loads(json.dumps(pr2_block_arts[-1])); neg1["review"]["verdict"] = "APPROVE"
chk("negative", "Rejects flipped BLOCK->APPROVE verdict", not validate_qwen_art(neg1)[0])
neg2 = json.loads(json.dumps(pr2_block_arts[-1])); neg2["review"]["risk_score"] = 12
chk("negative", "Rejects low risk_score on BLOCK", not validate_qwen_art(neg2)[0])
neg3 = json.loads(json.dumps(pr1_arts[-1])); neg3["review"]["risk_score"] = 88
chk("negative", "Rejects high risk_score on APPROVE", not validate_qwen_art(neg3)[0])
neg4 = json.loads(json.dumps(pr1_arts[-1])); neg4["review"]["summary"] += " peer AS 65999"
chk("negative", "Rejects hallucinated ASN 65999", not validate_qwen_art(neg4)[0])

passed = sum(1 for c in checks if c["ok"])
total = len(checks)
report = {
    "passed": passed,
    "total": total,
    "all_passed": passed == total,
    "routes_observed": {"core-r1": c1_rt, "edge-r2": e2_rt, "peer-r3": p3_rt},
    "checks": checks,
}
open(os.path.join(BASE, "judge_report.json"), "w").write(json.dumps(report, indent=2))
print(f"JUDGE_RESULT: {passed}/{total} PASSED")
for c in checks:
    if not c["ok"]:
        print("  FAIL:", c)
sys.exit(0 if passed == total else 1)
