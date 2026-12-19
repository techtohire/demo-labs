#!/usr/bin/env python3
"""Light-theme OpenTofu VyOS Drift CI + Qwen4-35B-A3B Web Dashboard on 127.0.0.1:8086."""
import html, http.server, json, pathlib, socketserver, sqlite3, sys, urllib.parse

LAB_DIR = pathlib.Path.home() / "opentofu-vyos-drift-qwen"
sys.path.insert(0, str(LAB_DIR / "scripts"))
sys.path.insert(0, str(LAB_DIR / "client"))

import drift_ci
import inject_drift
import qwen_advisor

def read_runs(limit=10):
    con = drift_ci.init_db()
    con.row_factory = sqlite3.Row
    rows = con.execute("SELECT * FROM ci_runs ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    con.close()
    out = []
    for r in rows:
        out.append({
            "id": r["id"], "ts": r["ts"], "action": r["action"],
            "exit_code": r["exit_code"], "status": r["status"],
            "drifted_count": r["drifted_count"], "bgp_prefixes_rcvd": r["bgp_prefixes_rcvd"],
            "bgp_routes": json.loads(r["bgp_routes_json"]),
            "diffs": json.loads(r["diffs_json"]),
            "qwen": json.loads(r["qwen_json"]) if r["qwen_json"] else None,
            "duration_s": r["duration_s"],
        })
    return out

def render_page():
    runs = read_runs(8)
    latest = runs[0] if runs else {}
    router = drift_ci.get_live_router_state()
    ec = latest.get("exit_code", 0)
    is_drift = (ec == 2)
    top_badge = '<span class="pill red">DRIFT DETECTED (exit 2)</span>' if is_drift else '<span class="pill green">COMPLIANT (exit 0)</span>'
    k_status = '<span style="color:#b91c1c">DRIFT_DETECTED</span>' if is_drift else f'<span style="color:#15803d">{html.escape(str(latest.get("status","CLEAN")))}</span>'
    routes_str = ", ".join(router.get("bgp_routes", [])) or "(none - 0 routes)"

    diff_rows = []
    key_count = 0
    for item in latest.get("diffs", []):
        for c in item.get("changes", []):
            key_count += 1
            diff_rows.append(
                f'<tr><td><code>{html.escape(item["address"])}</code><br><small style="color:#64748b">{html.escape(item["vyos_path"])}</small></td>'
                f'<td><code>{html.escape(c["key"])}</code></td>'
                f'<td class="live-val">{html.escape(str(c["live_value"]))}</td>'
                f'<td class="des-val">{html.escape(str(c["desired_value"]))}</td></tr>'
            )
    diff_html = "".join(diff_rows) if diff_rows else '<tr><td colspan="4" style="color:#15803d;font-weight:600">No changes. Live vyos-edge matches OpenTofu desired state.</td></tr>'

    # Find Qwen analysis on latest run or most recent drift run
    q = latest.get("qwen")
    if not q:
        for r in runs:
            if r.get("qwen"):
                q = r["qwen"]
                break
    if q:
        rl = str(q.get("risk_level", "LOW")).upper()
        rc = "#b91c1c" if rl in ("HIGH", "CRITICAL") else ("#b45309" if rl == "MEDIUM" else "#15803d")
        k_risk = f'<span style="color:{rc}">{html.escape(rl)}</span>'
        k_act = html.escape(str(q.get("recommended_action", "--")))
        meta = q.get("_meta") or {}
        q_meta = f'{html.escape(str(meta.get("model","qwen4-35b-a3b")))} ({meta.get("latency_s","?")}s)'
        cites = " ".join(f'<code>{html.escape(str(x))}</code>' for x in (q.get("citations") or [])[:8])
        q_html = (
            f'<p><b>Summary:</b> {html.escape(str(q.get("summary","")))}</p>'
            f'<p><b>BGP Control-Plane Impact:</b> {html.escape(str(q.get("bgp_impact","")))}</p>'
            f'<p><b>Blast Radius:</b> {html.escape(str(q.get("blast_radius","")))}</p>'
            f'<p><b>Recommended Action:</b> <code>{k_act}</code></p>'
            f'<p><b>Citations:</b> {cites}</p>'
        )
    else:
        k_risk = "--"
        k_act = "awaiting analysis"
        q_meta = "idle"
        q_html = "No Qwen analysis yet."

    hrows = []
    for r in runs:
        badge = '<span class="pill red">DRIFT</span>' if r["exit_code"] == 2 else f'<span class="pill green">{html.escape(r["status"])}</span>'
        qr = r["qwen"]["risk_level"] if r.get("qwen") else "--"
        hrows.append(
            f'<tr><td>#{r["id"]}</td><td>{html.escape(r["ts"])}</td><td><code>{html.escape(r["action"])}</code></td>'
            f'<td><b>{r["exit_code"]}</b></td><td>{badge}</td><td>{r["drifted_count"]}</td><td>{r["bgp_prefixes_rcvd"]}</td>'
            f'<td><code>{html.escape(", ".join(r["bgp_routes"]) or "none")}</code></td><td><b>{html.escape(str(qr))}</b></td><td>{r["duration_s"]}s</td></tr>'
        )

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta http-equiv="refresh" content="3">
<title>OpenTofu VyOS Drift CI + Qwen4-35B-A3B Advisor</title>
<style>
  :root {{
    --bg: #f8fafc; --card: #ffffff; --border: #cbd5e1; --ink: #0f172a; --muted: #475569;
    --blue: #1d4ed8; --blue-bg: #eff6ff; --green: #15803d; --green-bg: #f0fdf4;
    --amber: #b45309; --amber-bg: #fffbeb; --red: #b91c1c; --red-bg: #fef2f2;
  }}
  * {{ box-sizing: border-box; }}
  body {{ margin: 0; font-family: "Segoe UI", system-ui, -apple-system, sans-serif; background: var(--bg); color: var(--ink); }}
  header {{ background: #ffffff; border-bottom: 2px solid #e2e8f0; padding: 14px 24px; display: flex; justify-content: space-between; align-items: center; }}
  header h1 {{ margin: 0; font-size: 21px; font-weight: 700; color: #0f172a; }}
  header .sub {{ font-size: 13px; color: var(--muted); margin-top: 2px; }}
  .pill {{ display: inline-block; padding: 4px 12px; border-radius: 999px; font-size: 12px; font-weight: 700; border: 1px solid; }}
  .pill.green {{ color: var(--green); background: var(--green-bg); border-color: #86efac; }}
  .pill.red {{ color: var(--red); background: var(--red-bg); border-color: #fca5a5; }}
  .pill.blue {{ color: var(--blue); background: var(--blue-bg); border-color: #93c5fd; }}
  main {{ max-width: 1460px; margin: 16px auto; padding: 0 20px 28px; }}
  .grid4 {{ display: grid; grid-template-columns: repeat(4, 1fr); gap: 14px; margin-bottom: 14px; }}
  .grid2 {{ display: grid; grid-template-columns: 1.12fr 1fr; gap: 14px; margin-bottom: 14px; }}
  .card {{ background: var(--card); border: 1px solid var(--border); border-radius: 10px; padding: 15px; box-shadow: 0 1px 2px rgba(15,23,42,.04); }}
  .card h2 {{ margin: 0 0 10px; font-size: 15px; font-weight: 700; color: #0f172a; display: flex; justify-content: space-between; align-items: center; }}
  .kpi-label {{ font-size: 11px; color: var(--muted); text-transform: uppercase; letter-spacing: .04em; font-weight: 700; }}
  .kpi-val {{ font-size: 22px; font-weight: 800; margin-top: 4px; }}
  .kpi-sub {{ font-size: 12px; color: var(--muted); margin-top: 4px; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 12.5px; }}
  th, td {{ text-align: left; padding: 7px 9px; border-bottom: 1px solid #e2e8f0; vertical-align: top; }}
  th {{ background: #f8fafc; color: var(--muted); font-weight: 700; font-size: 11px; text-transform: uppercase; }}
  code {{ background: #f1f5f9; padding: 2px 5px; border-radius: 4px; font-family: Consolas, monospace; font-size: 11.5px; color: #0f172a; }}
  .live-val {{ color: var(--red); font-weight: 700; }}
  .des-val {{ color: var(--green); font-weight: 700; }}
  .qwen-box {{ background: #f8fafc; border: 1px solid #cbd5e1; border-radius: 8px; padding: 11px; font-size: 12.5px; line-height: 1.48; }}
  .qwen-box p {{ margin: 5px 0; }}
</style>
</head>
<body>
<header>
  <div>
    <h1>OpenTofu for VyOS &middot; Drift CI + Qwen4-35B-A3B Advisor</h1>
    <div class="sub">Real GNS3 VyOS Rolling Routers (AS 65001 &harr; AS 65002) &middot; OpenTofu v1.9.0 + foltik/vyos v0.3.4 &middot; Strict TLS HTTPS API</div>
  </div>
  <div>{top_badge}</div>
</header>
<main>
  <div class="grid4">
    <div class="card"><div class="kpi-label">Latest CI Status</div><div class="kpi-val">{k_status}</div><div class="kpi-sub">exit code: {ec} | run #{latest.get("id","--")}</div></div>
    <div class="card"><div class="kpi-label">Drifted Resources</div><div class="kpi-val">{latest.get("drifted_count",0)} / 4</div><div class="kpi-sub">managed VyOS config trees</div></div>
    <div class="card"><div class="kpi-label">Live eBGP (AS 65002)</div><div class="kpi-val">{html.escape(router.get("peer_state","--"))}</div><div class="kpi-sub">RIB: {html.escape(routes_str)}</div></div>
    <div class="card"><div class="kpi-label">Qwen Risk Verdict</div><div class="kpi-val">{k_risk}</div><div class="kpi-sub">{k_act}</div></div>
  </div>
  <div class="grid2">
    <div class="card">
      <h2>Structured OpenTofu Plan Diff <span class="pill blue">{key_count} key changes</span></h2>
      <table><thead><tr><th>OpenTofu Resource</th><th>Config Key</th><th>Live (Drifted)</th><th>Desired (Git)</th></tr></thead><tbody>{diff_html}</tbody></table>
    </div>
    <div class="card">
      <h2>Qwen4-35B-A3B Impact Analysis <span class="pill blue">{q_meta}</span></h2>
      <div class="qwen-box">{q_html}</div>
    </div>
  </div>
  <div class="card">
    <h2>CI Run History (SQLite: drift_ci.db)</h2>
    <table><thead><tr><th>Run #</th><th>Timestamp</th><th>Action</th><th>Exit</th><th>Status</th><th>Drifted</th><th>BGP Pfx</th><th>Routes in RIB</th><th>Qwen Risk</th><th>Dur</th></tr></thead><tbody>{"".join(hrows)}</tbody></table>
  </div>
</main>
</body>
</html>"""

class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, fmt, *args): pass
    def _send(self, code, ctype, body):
        raw = body.encode("utf-8") if isinstance(body, str) else body
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        p = urllib.parse.urlparse(self.path).path
        if p == "/":
            return self._send(200, "text/html; charset=utf-8", render_page())
        if p == "/api/health":
            return self._send(200, "application/json", json.dumps({"ok": True, "service": "opentofu-vyos-drift-ci"}))
        if p == "/api/state":
            runs = read_runs(10)
            return self._send(200, "application/json", json.dumps({"latest": runs[0] if runs else None, "runs": runs, "router": drift_ci.get_live_router_state()}))
        return self._send(404, "application/json", json.dumps({"error": "not found"}))

    def do_POST(self):
        p = urllib.parse.urlparse(self.path).path
        if p == "/api/check": return self._send(200, "application/json", json.dumps(drift_ci.run_check()))
        if p == "/api/drift":
            inject_drift.inject()
            return self._send(200, "application/json", json.dumps(drift_ci.run_check()))
        if p == "/api/analyze": return self._send(200, "application/json", json.dumps(qwen_advisor.analyze_latest_run()))
        if p == "/api/remediate": return self._send(200, "application/json", json.dumps(drift_ci.run_remediate()))
        return self._send(404, "application/json", json.dumps({"error": "not found"}))

class ThreadingServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    allow_reuse_address = True

if __name__ == "__main__":
    srv = ThreadingServer(("0.0.0.0", 8086), Handler)
    print("Dashboard listening on http://0.0.0.0:8086", flush=True)
    srv.serve_forever()
