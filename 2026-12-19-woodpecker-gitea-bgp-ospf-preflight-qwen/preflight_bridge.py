#!/usr/bin/env python3
import http.server, json, os, re, socketserver, subprocess, time, urllib.request, urllib.error

BASE = os.path.expanduser("~/woodpecker-gitea-bgp-ospf-preflight-qwen")
META_PATH = os.path.join(BASE, "gns3_meta.json")
ENV_PATH = os.path.join(BASE, ".env")
QWEN_ENV_PATH = os.path.expanduser("~/.secrets/qwen.env")
ART_DIR = os.path.join(BASE, "artifacts")
os.makedirs(ART_DIR, exist_ok=True)

def load_kv(path):
    d = {}
    if os.path.exists(path):
        for ln in open(path):
            ln = ln.strip()
            if "=" in ln and not ln.startswith("#"):
                k, v = ln.split("=", 1)
                d[k.strip()] = v.strip().strip('"').strip("'")
    return d

def docker_exec(cid, cmd, stdin_bytes=None):
    return subprocess.run(
        ["docker", "exec"] + (["-i"] if stdin_bytes is not None else []) + [cid] + cmd,
        input=stdin_bytes, capture_output=True, timeout=30
    )

def read_router_state(cid):
    st = {}
    for key, vcmd in [
        ("ospf_neighbors", "show ip ospf neighbor"),
        ("bgp_summary", "show bgp ipv4 unicast summary"),
        ("bgp_routes", "show ip route bgp"),
    ]:
        r = docker_exec(cid, ["vtysh", "-c", vcmd])
        st[key] = r.stdout.decode("utf-8", "ignore").strip()
    return st

def parse_bgp_established(summary_text):
    est = {}
    for ln in summary_text.splitlines():
        m = re.match(r"^\s*(\d+\.\d+\.\d+\.\d+)\s+4\s+(\d+)\s+\d+\s+\d+\s+\d+\s+\d+\s+\d+\s+\S+\s+(\S+)", ln)
        if m:
            nbr, asn, state = m.group(1), int(m.group(2)), m.group(3)
            est[nbr] = {"as": asn, "state": state, "established": state.isdigit(), "pfx_rcd": int(state) if state.isdigit() else 0}
    return est

def parse_ospf_full(ospf_text):
    full = []
    for ln in ospf_text.splitlines():
        m = re.match(r"^\s*(\d+\.\d+\.\d+\.\d+)\s+\d+\s+(Full/\S+)", ln)
        if m:
            full.append({"neighbor_id": m.group(1), "state": m.group(2)})
    return full

def parse_bgp_routes(route_text):
    return sorted(set(re.findall(r"B>\*?\s+(\d+\.\d+\.\d+\.\d+/\d+)", route_text)))

def evaluate_state(states, expected_routes):
    checks = []
    c1_ospf = parse_ospf_full(states["core-r1"]["ospf_neighbors"])
    e2_ospf = parse_ospf_full(states["edge-r2"]["ospf_neighbors"])
    checks.append({"check": "core-r1 OSPF Full with 10.255.0.2", "ok": any(x["neighbor_id"] == "10.255.0.2" for x in c1_ospf)})
    checks.append({"check": "edge-r2 OSPF Full with 10.255.0.1", "ok": any(x["neighbor_id"] == "10.255.0.1" for x in e2_ospf)})

    c1_bgp = parse_bgp_established(states["core-r1"]["bgp_summary"])
    e2_bgp = parse_bgp_established(states["edge-r2"]["bgp_summary"])
    p3_bgp = parse_bgp_established(states["peer-r3"]["bgp_summary"])
    checks.append({"check": "core-r1 iBGP Established with 10.255.0.2 (AS 65100)", "ok": c1_bgp.get("10.255.0.2", {}).get("established", False)})
    checks.append({"check": "edge-r2 iBGP Established with 10.255.0.1 (AS 65100)", "ok": e2_bgp.get("10.255.0.1", {}).get("established", False)})
    checks.append({"check": "edge-r2 eBGP Established with 10.20.23.2 (AS 65200)", "ok": e2_bgp.get("10.20.23.2", {}).get("established", False) and e2_bgp.get("10.20.23.2", {}).get("as") == 65200})
    checks.append({"check": "peer-r3 eBGP Established with 10.20.23.1 (AS 65100)", "ok": p3_bgp.get("10.20.23.1", {}).get("established", False)})

    routes_by_router = {r: parse_bgp_routes(states[r]["bgp_routes"]) for r in ["core-r1", "edge-r2", "peer-r3"]}
    for rtr, exp_list in expected_routes.items():
        for pfx in exp_list:
            checks.append({"check": f"{rtr} learned BGP prefix {pfx}", "ok": pfx in routes_by_router.get(rtr, [])})

    for forbidden in ["10.10.12.0/30", "10.255.0.1/32", "10.255.0.2/32", "0.0.0.0/0"]:
        checks.append({"check": f"peer-r3 no leaked prefix {forbidden}", "ok": forbidden not in routes_by_router["peer-r3"]})

    all_ok = all(c["ok"] for c in checks)
    return all_ok, checks, routes_by_router

def handle_gns3_verify(payload):
    meta = json.load(open(META_PATH))
    nodes = meta["nodes"]
    configs = payload.get("configs", {})
    expected_routes = payload.get("expected_routes", {
        "core-r1": ["10.200.0.0/24"],
        "edge-r2": ["10.100.1.0/24", "10.200.0.0/24"],
        "peer-r3": ["10.100.1.0/24"],
    })
    rollback_on_fail = payload.get("rollback_on_fail", True)

    backups = {}
    for name in ["core-r1", "edge-r2", "peer-r3"]:
        cid = nodes[name]["container_id"]
        backups[name] = docker_exec(cid, ["cat", "/etc/frr/frr.conf"]).stdout

    for name, cfg_txt in configs.items():
        if name in nodes:
            cid = nodes[name]["container_id"]
            docker_exec(cid, ["sh", "-c", "cat > /etc/frr/frr.conf && chown frr:frr /etc/frr/frr.conf"], cfg_txt.encode("utf-8"))
            docker_exec(cid, ["sh", "-c", "ip link set lo up; ip link set eth0 up; ip link set eth1 up 2>/dev/null || true; service frr restart"])

    deadline = time.time() + 30
    states = {}
    all_ok = False
    checks = []
    routes_by_router = {}
    while time.time() < deadline:
        time.sleep(3)
        states = {name: read_router_state(nodes[name]["container_id"]) for name in ["core-r1", "edge-r2", "peer-r3"]}
        all_ok, checks, routes_by_router = evaluate_state(states, expected_routes)
        if all_ok:
            break

    rolled_back = False
    if not all_ok and rollback_on_fail:
        for name, bdata in backups.items():
            cid = nodes[name]["container_id"]
            docker_exec(cid, ["sh", "-c", "cat > /etc/frr/frr.conf && chown frr:frr /etc/frr/frr.conf"], bdata)
            docker_exec(cid, ["sh", "-c", "service frr restart"])
        rolled_back = True

    return {
        "ok": all_ok,
        "rolled_back": rolled_back,
        "checks": checks,
        "routes_by_router": routes_by_router,
        "states": states,
    }

def handle_qwen_review(payload):
    qenv = load_kv(QWEN_ENV_PATH)
    base_url = qenv["QWEN_BASE_URL"].rstrip("/")
    api_key = qenv["QWEN_API_KEY"]
    model = qenv.get("QWEN_MODEL", "qwen4-35b-a3b")
    curl = (base_url + "/chat/completions") if base_url.endswith("/v1") else (base_url + "/v1/chat/completions")

    sys_prompt = (
        "You are a senior network reliability engineer reviewing a BGP/OSPF configuration Pull Request "
        "in an automated Woodpecker CI + Gitea pre-flight gate. "
        "You MUST return ONLY valid JSON (no markdown fences) with keys: "
        "verdict ('APPROVE' or 'BLOCK'), risk_score (integer 0-100), summary (string), "
        "findings (list of {severity, router, issue, evidence}), "
        "remediation (list of strings), grounded_evidence (list of strings). "
        "Rules: "
        "1. Base every claim ONLY on the provided lint results, git diff, and live GNS3 FRR vtysh outputs. Never invent routers, prefixes, or ASNs. "
        "2. If lint_ok is false OR gns3_ok is false, verdict MUST be 'BLOCK' and risk_score >= 70. "
        "3. If lint_ok is true AND gns3_ok is true, verdict MUST be 'APPROVE' and risk_score <= 25."
    )
    user_prompt = json.dumps({
        "pr_number": payload.get("pr_number"),
        "pr_title": payload.get("pr_title"),
        "commit_sha": payload.get("commit_sha"),
        "lint_ok": payload.get("lint_ok"),
        "lint_findings": payload.get("lint_findings", []),
        "gns3_ok": payload.get("gns3_ok"),
        "gns3_checks": payload.get("gns3_checks", []),
        "gns3_routes": payload.get("gns3_routes", {}),
        "diff": payload.get("diff", "")[:4000],
    }, indent=2)

    body = json.dumps({
        "model": model,
        "messages": [
            {"role": "system", "content": sys_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": 0.1,
        "max_tokens": 2400,
        "response_format": {"type": "json_object"},
        "chat_template_kwargs": {"enable_thinking": False},
    }).encode("utf-8")
    req = urllib.request.Request(curl, data=body, headers={
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    })
    with urllib.request.urlopen(req, timeout=180) as r:
        resp = json.loads(r.read().decode("utf-8"))
    raw = resp["choices"][0]["message"].get("content", "").strip()
    fence = chr(96) * 3
    if raw.startswith(fence):
        raw = raw.split("\n", 1)[1] if "\n" in raw else raw
    if raw.endswith(fence):
        raw = raw[:-3].strip()
    m = re.search(r"\{.*\}", raw, re.S)
    parsed = json.loads(m.group(0) if m else raw)

    pr_num = payload.get("pr_number", "0")
    ts = int(time.time())
    art_file = os.path.join(ART_DIR, f"qwen_pr{pr_num}_{ts}.json")
    with open(art_file, "w") as f:
        json.dump({
            "timestamp": ts,
            "pr_number": pr_num,
            "commit_sha": payload.get("commit_sha"),
            "model": model,
            "lint_ok": payload.get("lint_ok"),
            "gns3_ok": payload.get("gns3_ok"),
            "review": parsed,
        }, f, indent=2)
    return {"ok": True, "model": model, "artifact": os.path.basename(art_file), "review": parsed}

def handle_gitea_comment(payload):
    env = load_kv(ENV_PATH)
    tok = env["GITEA_TOKEN"]
    repo = payload.get("repo", "netops/bgp-ospf-configs")
    pr = payload["pr_number"]
    body_md = payload["body"]
    req = urllib.request.Request(
        f"http://127.0.0.1:3100/api/v1/repos/{repo}/issues/{pr}/comments",
        data=json.dumps({"body": body_md}).encode("utf-8"),
        headers={"Authorization": f"token {tok}", "Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as r:
        j = json.loads(r.read().decode("utf-8"))
    return {"ok": True, "comment_id": j.get("id")}

class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        print(f"[bridge] {self.address_string()} - {fmt % args}", flush=True)

    def _send(self, code, obj):
        b = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if self.path == "/health":
            self._send(200, {"status": "ok", "service": "preflight-bridge"})
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self):
        n = int(self.headers.get("Content-Length", "0"))
        payload = json.loads(self.rfile.read(n).decode("utf-8")) if n else {}
        try:
            if self.path == "/gns3/verify":
                self._send(200, handle_gns3_verify(payload))
            elif self.path == "/qwen/review":
                self._send(200, handle_qwen_review(payload))
            elif self.path == "/gitea/comment":
                self._send(200, handle_gitea_comment(payload))
            else:
                self._send(404, {"error": "not found"})
        except Exception as e:
            import traceback; traceback.print_exc()
            self._send(500, {"ok": False, "error": f"{type(e).__name__}: {e}"})

class ThreadedHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    allow_reuse_address = True

if __name__ == "__main__":
    srv = ThreadedHTTPServer(("127.0.0.1", 8190), Handler)
    print("PREFLIGHT_BRIDGE_LISTENING 127.0.0.1:8190", flush=True)
    srv.serve_forever()
