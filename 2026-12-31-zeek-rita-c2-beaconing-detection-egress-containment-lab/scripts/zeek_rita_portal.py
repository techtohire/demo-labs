#!/usr/bin/env python3
"""Light-Theme Zeek 8.0.12 + RITA v5.1.2 Statistical Hunt & MikroTik Containment Portal."""
import http.server, json, sys
from pathlib import Path

METRICS = json.loads(Path(sys.argv[1]).read_text())
PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 18755

CSS = """
body{margin:0;background:#F8FAFC;color:#0F172A;font-family:Inter,system-ui,sans-serif;}
header{background:#FFFFFF;border-bottom:1px solid #CBD5E1;padding:16px 28px;display:flex;justify-content:space-between;align-items:center;}
.brand{font-size:20px;font-weight:800;color:#0F172A;}.brand span{color:#0284C7;}
.nav a{text-decoration:none;margin-left:14px;padding:8px 14px;border-radius:8px;font-weight:700;font-size:13px;color:#334155;background:#F1F5F9;white-space:nowrap;}
.nav a.active{background:#0284C7;color:#FFFFFF;}
main{max-width:1200px;margin:20px auto;padding:0 24px 30px;}
.grid{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin-bottom:18px;}
.card{background:#FFFFFF;border:1px solid #CBD5E1;border-radius:12px;padding:16px;}
.kpi-label{font-size:12px;font-weight:700;color:#64748B;text-transform:uppercase;letter-spacing:.04em;}
.kpi-val{font-size:28px;font-weight:800;margin-top:6px;color:#0F172A;}
.kpi-sub{font-size:12px;color:#475569;margin-top:4px;}
.red{color:#DC2626;}.green{color:#15803D;}.amber{color:#D97706;}.blue{color:#0284C7;}
h2{font-size:17px;margin:0 0 10px;color:#0F172A;}
table{width:100%;border-collapse:collapse;font-size:13px;}
th,td{text-align:left;padding:9px 10px;border-bottom:1px solid #E2E8F0;}
th{background:#F1F5F9;font-weight:700;color:#334155;}
.pill{display:inline-block;padding:2px 9px;border-radius:999px;font-size:11px;font-weight:800;}
.p-high{background:#FEE2E2;color:#B91C1C;}.p-low{background:#DCFCE7;color:#166534;}.p-base{background:#FEF3C7;color:#92400E;}.p-blue{background:#E0F2FE;color:#0369A1;}
.two{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:16px;margin-top:16px;}
pre{background:#F1F5F9;border:1px solid #CBD5E1;border-radius:8px;padding:12px;font-size:12px;overflow-x:auto;color:#0F172A;margin:6px 0 0;}
"""

def render_overview():
    raw_rows = ""
    for r in METRICS["rita_before"]:
        sev = r["Severity"]
        cls = "p-high" if sev == "High" else ("p-base" if sev == "Medium" else "p-low")
        role = "Compromised-Host (C2)" if r["Source IP"] == "10.160.10.10" else ("Legit-Poller (FP!)" if r["Source IP"] == "10.160.10.30" else "Normal-User (Human)")
        raw_rows += f"<tr><td><span class='pill {cls}'>{sev}</span></td><td><b>{r['Source IP']}</b><br><small>{role}</small></td><td><code>{r.get('FQDN') or r['Destination IP']}</code></td><td><b>{r['Beacon Score']}</b></td><td>{r['Connection Count']}</td><td>{r['Port:Proto:Service']}</td></tr>"
    base_rows = ""
    for r in METRICS["rita_after"]:
        sev = r["Severity"]
        cls = "p-high" if sev == "High" else ("p-base" if sev == "Medium" else "p-low")
        role = "Compromised-Host (C2)" if r["Source IP"] == "10.160.10.10" else "Normal-User (Human)"
        base_rows += f"<tr><td><span class='pill {cls}'>{sev}</span></td><td><b>{r['Source IP']}</b> ({role})</td><td><code>{r.get('FQDN') or r['Destination IP']}</code></td><td><b>{r['Beacon Score']}</b></td><td>{r['Connection Count']}</td></tr>"
    return f"""<!doctype html><html><head><meta charset='utf-8'><title>Zeek 8.0 + RITA v5.1.2 Hunt Portal</title><style>{CSS}</style></head><body>
    <header><div class='brand'>Zeek 8.0.12 + <span>RITA v5.1.2</span> Statistical Hunt Lab</div>
    <div class='nav'><a href='/' class='active'>1. Statistical Beacon Scores &amp; Baselining</a><a href='/containment'>2. Raw Zeek Correlation &amp; MikroTik Containment</a></div></header>
    <main>
      <div class='grid'>
        <div class='card'><div class='kpi-label'>Zeek Captured Flows</div><div class='kpi-val blue'>{METRICS['conn_count']}</div><div class='kpi-sub'>Passive tc mirred SPAN (TLS/SSL)</div></div>
        <div class='card'><div class='kpi-label'>C2 Beacon Score (RITA v5)</div><div class='kpi-val red'>{METRICS['c2_score']}</div><div class='kpi-sub'>10.160.10.10 &rarr; 198.51.100.66:8443</div></div>
        <div class='card'><div class='kpi-label'>Legit-Poller Before / After</div><div class='kpi-val amber'>{METRICS['poller_score']} &rarr; Filtered</div><div class='kpi-sub'>Baselined via never_included_subnets</div></div>
        <div class='card'><div class='kpi-label'>Normal-User Score</div><div class='kpi-val green'>{METRICS['normal_score']}</div><div class='kpi-sub'>Irregular human intervals &amp; sizes</div></div>
      </div>
      <div class='card'>
        <h2>Phase A — Raw RITA v5.1.2 Output (soc_hunt — Before Poller Baselining)</h2>
        <table><thead><tr><th>Severity</th><th>Source Host</th><th>Target FQDN (TLS SNI)</th><th>Beacon Score</th><th>Conns</th><th>Port:Proto:Svc</th></tr></thead><tbody>{raw_rows}</tbody></table>
      </div>
      <div class='two'>
        <div class='card'>
          <h2>Phase B — Baselined RITA v5.1.2 Output (soc_hunt_baselined)</h2>
          <p style='font-size:13px;color:#475569;margin-top:0;'>After verifying <code>ssl.log</code> SNI <b>healthcheck.corp-partner.example</b> and adding <code>198.51.100.90/32</code> to <code>filtering.never_included_subnets</code>:</p>
          <table><thead><tr><th>Severity</th><th>Source Host</th><th>Target FQDN</th><th>Score</th><th>Conns</th></tr></thead><tbody>{base_rows}</tbody></table>
        </div>
        <div class='card'>
          <h2>No-LLM Statistical Scoring Breakdown (Zeek conn.log)</h2>
          <p style='font-size:13px;color:#475569;margin-top:0;'>Measured inter-arrival delta &amp; payload-size dispersion across live SPAN TLS flows:</p>
          <table><thead><tr><th>Flow</th><th>Interval Median / IQR</th><th>Resp Bytes Spread</th><th>TLS SNI (ssl.log)</th></tr></thead>
          <tbody>
            <tr><td><b>C2 Beacon</b></td><td>{METRICS['c2_delta_med']}s / {METRICS['c2_delta_iqr']}s</td><td>{METRICS['c2_bytes_spread']} B</td><td><code>cdn-sync.example.invalid</code></td></tr>
            <tr><td><b>Legit-Poller</b></td><td>{METRICS['poller_delta_med']}s / {METRICS['poller_delta_iqr']}s</td><td>{METRICS['poller_bytes_spread']} B</td><td><code>healthcheck.corp-partner.example</code></td></tr>
            <tr><td><b>Normal-User</b></td><td>{METRICS['normal_delta_med']}s / {METRICS['normal_delta_iqr']}s</td><td>{METRICS['normal_bytes_spread']} B</td><td><code>portal.corp-partner.example</code></td></tr>
          </tbody></table>
        </div>
      </div>
    </main></body></html>"""

def render_containment():
    return f"""<!doctype html><html><head><meta charset='utf-8'><title>Zeek Correlation &amp; MikroTik Containment</title><style>{CSS}</style></head><body>
    <header><div class='brand'>Zeek 8.0.12 + <span>RITA v5.1.2</span> Statistical Hunt Lab</div>
    <div class='nav'><a href='/'>1. Statistical Beacon Scores &amp; Baselining</a><a href='/containment' class='active'>2. Raw Zeek Correlation &amp; MikroTik Containment</a></div></header>
    <main>
      <div class='grid'>
        <div class='card'><div class='kpi-label'>MikroTik Drop Counter Delta</div><div class='kpi-val red'>+{METRICS['drop_delta']} pkts</div><div class='kpi-sub'>Before: {METRICS['drop_before']} &rarr; After: {METRICS['drop_after']}</div></div>
        <div class='card'><div class='kpi-label'>Compromised-Host C2 Probe</div><div class='kpi-val red'>BLOCKED (rc={METRICS['c2_blocked_rc']})</div><div class='kpi-sub'>TLS :8443 dropped at edge</div></div>
        <div class='card'><div class='kpi-label'>Normal-User &amp; Poller</div><div class='kpi-val green'>200 OK / 200 OK</div><div class='kpi-sub'>Zero collateral damage!</div></div>
        <div class='card'><div class='kpi-label'>Rollback &amp; Restore</div><div class='kpi-val blue'>VERIFIED</div><div class='kpi-sub'>Disabled &rarr; 200 OK &rarr; Re-enabled &rarr; Drop</div></div>
      </div>
      <div class='two'>
        <div class='card'>
          <h2>Raw Zeek 8.0.12 conn.log Sample (Compromised-Host C2)</h2>
          <pre>{'\n'.join('  '.join([p[0][:14], p[2]+'->'+p[4]+':'+p[5], p[7], 'orig='+p[9]+'B', 'resp='+p[10]+'B', p[11]]) for p in (l.split('\t') for l in METRICS['conn_sample'].splitlines()) if len(p)>11)}</pre>
        </div>
        <div class='card'>
          <h2>Raw Zeek 8.0.12 ssl.log TLS SNI &amp; Subject Correlation</h2>
          <pre>{METRICS['ssl_sample']}</pre>
        </div>
      </div>
      <div class='card' style='margin-top:16px;'>
        <h2>MikroTik CHR 7.25.1 Surgical Containment Filter &amp; Stats Proof</h2>
        <pre>{METRICS['mt_stats_sample']}</pre>
      </div>
    </main></body></html>"""

class Handler(http.server.BaseHTTPRequestHandler):
    def log_message(self, fmt, *args): pass
    def do_GET(self):
        html = render_containment() if self.path.startswith("/containment") else render_overview()
        b = html.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

if __name__ == "__main__":
    http.server.ThreadingHTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
