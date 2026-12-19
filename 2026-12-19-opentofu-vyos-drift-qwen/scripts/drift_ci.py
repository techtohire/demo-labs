#!/usr/bin/env python3
"""OpenTofu Drift CI runner + SQLite persistence + live VyOS HTTPS operational state."""
import argparse, datetime, json, os, pathlib, re, sqlite3, subprocess, time
import requests, pexpect

LAB_DIR = pathlib.Path.home() / "opentofu-vyos-drift-qwen"
TOFU_DIR = LAB_DIR / "tofu"
DATA_DIR = LAB_DIR / "data"
DB_PATH = DATA_DIR / "drift_ci.db"
PLAN_BIN = DATA_DIR / "tfplan.bin"
CA_CERT = str(LAB_DIR / "certs" / "ca.crt")
VYOS_URL = os.environ.get("VYOS_URL", "https://192.168.122.101")
VYOS_API_KEY = os.environ.get("VYOS_API_KEY", "vyos-tofu-lab-key-2026")
VYOS_HOST = os.environ.get("VYOS_HOST", "192.168.122.101")
VYOS_PASS = os.environ.get("VYOS_LAB_PASSWORD", "NetOpsLab2026!")

def init_db():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(DB_PATH)
    con.execute("""
        CREATE TABLE IF NOT EXISTS ci_runs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            ts TEXT NOT NULL,
            action TEXT NOT NULL,
            exit_code INTEGER NOT NULL,
            status TEXT NOT NULL,
            drifted_count INTEGER NOT NULL,
            bgp_prefixes_rcvd INTEGER NOT NULL,
            bgp_routes_json TEXT NOT NULL,
            diffs_json TEXT NOT NULL,
            plan_text TEXT NOT NULL,
            qwen_json TEXT,
            duration_s REAL NOT NULL
        )
    """)
    con.commit()
    return con

def tofu_env():
    env = os.environ.copy()
    env["PATH"] = f"{pathlib.Path.home() / '.local/bin'}:{env.get('PATH', '')}"
    env["SSL_CERT_FILE"] = CA_CERT
    env["TF_VAR_vyos_api_key"] = VYOS_API_KEY
    return env

def vyos_show(path_list):
    r = requests.post(
        f"{VYOS_URL}/show",
        data={"data": json.dumps({"op": "show", "path": path_list}), "key": VYOS_API_KEY},
        verify=CA_CERT,
        timeout=15,
    )
    r.raise_for_status()
    j = r.json()
    return j.get("data", "") if j.get("success") else ""

def get_live_router_state():
    bgp_sum = vyos_show(["ip", "bgp", "summary"])
    bgp_routes_txt = vyos_show(["ip", "route", "bgp"])
    static_routes_txt = vyos_show(["ip", "route", "static"])
    routes = re.findall(r"B>\*\s+(\d+\.\d+\.\d+\.\d+/\d+)", bgp_routes_txt)
    pfx_rcvd = 0
    peer_state = "Unknown"
    for line in bgp_sum.splitlines():
        if line.strip().startswith("10.10.12.2"):
            parts = line.split()
            if len(parts) >= 10:
                val = parts[9]
                if val.isdigit():
                    pfx_rcvd = int(val)
                    peer_state = f"Established ({pfx_rcvd} pfx)"
                else:
                    peer_state = val
    return {
        "router": "vyos-edge",
        "mgmt_ip": VYOS_HOST,
        "local_as": 65001,
        "peer_ip": "10.10.12.2",
        "peer_as": 65002,
        "peer_state": peer_state,
        "bgp_prefixes_rcvd": pfx_rcvd,
        "bgp_routes": sorted(routes),
        "bgp_summary": bgp_sum.strip(),
        "bgp_routes_text": bgp_routes_txt.strip(),
        "static_routes_text": static_routes_txt.strip(),
    }

def parse_plan_diffs():
    r = subprocess.run(
        ["tofu", "show", "-json", str(PLAN_BIN)],
        cwd=str(TOFU_DIR), env=tofu_env(), capture_output=True, text=True, check=True,
    )
    plan = json.loads(r.stdout)
    diffs = []
    for rc in plan.get("resource_changes", []):
        ch = rc.get("change", {})
        actions = ch.get("actions", [])
        if actions == ["no-op"]:
            continue
        before_cfg = (ch.get("before") or {}).get("configs", {}) or {}
        after_cfg = (ch.get("after") or {}).get("configs", {}) or {}
        changes = []
        for k in sorted(set(before_cfg) | set(after_cfg)):
            if before_cfg.get(k) != after_cfg.get(k):
                changes.append({
                    "key": k,
                    "live_value": before_cfg.get(k),
                    "desired_value": after_cfg.get(k),
                })
        diffs.append({
            "address": rc["address"],
            "vyos_path": (ch.get("after") or ch.get("before") or {}).get("path", ""),
            "actions": actions,
            "changes": changes,
        })
    return diffs

def soft_reset_bgp_in():
    c = pexpect.spawn(
        f"ssh -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null vyos@{VYOS_HOST}",
        encoding="utf-8", timeout=20,
    )
    c.expect("password:")
    c.sendline(VYOS_PASS)
    c.expect(r":~\$")
    c.sendline("reset ip bgp 10.10.12.2 soft in")
    c.expect(r":~\$", timeout=15)
    c.sendline("exit")
    c.close()
    time.sleep(2)

def run_check():
    t0 = time.time()
    con = init_db()
    proc = subprocess.run(
        ["tofu", "plan", "-detailed-exitcode", "-parallelism=1", f"-out={PLAN_BIN}", "-no-color"],
        cwd=str(TOFU_DIR), env=tofu_env(), capture_output=True, text=True,
    )
    rc = proc.returncode
    plan_text = (proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")
    diffs = parse_plan_diffs() if rc in (0, 2) and PLAN_BIN.exists() else []
    router = get_live_router_state()
    status = "CLEAN" if rc == 0 else ("DRIFT_DETECTED" if rc == 2 else "ERROR")
    dur = round(time.time() - t0, 2)
    ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cur = con.execute(
        """INSERT INTO ci_runs (ts, action, exit_code, status, drifted_count, bgp_prefixes_rcvd,
           bgp_routes_json, diffs_json, plan_text, qwen_json, duration_s)
           VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
        (ts, "drift_check", rc, status, len(diffs), router["bgp_prefixes_rcvd"],
         json.dumps(router["bgp_routes"]), json.dumps(diffs), plan_text, None, dur),
    )
    run_id = cur.lastrowid
    con.commit()
    con.close()
    return {
        "run_id": run_id, "ts": ts, "action": "drift_check", "exit_code": rc,
        "status": status, "drifted_count": len(diffs), "diffs": diffs,
        "router": router, "duration_s": dur, "plan_text": plan_text,
    }

def run_remediate():
    t0 = time.time()
    con = init_db()
    if not PLAN_BIN.exists():
        run_check()
    proc = subprocess.run(
        ["tofu", "apply", "-auto-approve", "-parallelism=1", str(PLAN_BIN), "-no-color"],
        cwd=str(TOFU_DIR), env=tofu_env(), capture_output=True, text=True,
    )
    apply_out = (proc.stdout or "") + ("\n" + proc.stderr if proc.stderr else "")
    soft_reset_bgp_in()
    verify = subprocess.run(
        ["tofu", "plan", "-detailed-exitcode", "-parallelism=1", f"-out={PLAN_BIN}", "-no-color"],
        cwd=str(TOFU_DIR), env=tofu_env(), capture_output=True, text=True,
    )
    rc = verify.returncode
    diffs = parse_plan_diffs() if rc in (0, 2) else []
    router = get_live_router_state()
    status = "REMEDIATED_CLEAN" if rc == 0 else "DRIFT_REMAINS"
    dur = round(time.time() - t0, 2)
    ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cur = con.execute(
        """INSERT INTO ci_runs (ts, action, exit_code, status, drifted_count, bgp_prefixes_rcvd,
           bgp_routes_json, diffs_json, plan_text, qwen_json, duration_s)
           VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
        (ts, "remediate_apply", rc, status, len(diffs), router["bgp_prefixes_rcvd"],
         json.dumps(router["bgp_routes"]), json.dumps(diffs),
         apply_out + "\n--- VERIFY ---\n" + verify.stdout, None, dur),
    )
    run_id = cur.lastrowid
    con.commit()
    con.close()
    return {
        "run_id": run_id, "ts": ts, "action": "remediate_apply", "exit_code": rc,
        "status": status, "drifted_count": len(diffs), "diffs": diffs,
        "router": router, "duration_s": dur, "plan_text": apply_out,
    }

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["check", "remediate", "status"])
    args = ap.parse_args()
    res = run_check() if args.cmd == "check" else (run_remediate() if args.cmd == "remediate" else get_live_router_state())
    print(json.dumps(res, indent=2))

if __name__ == "__main__":
    main()
