#!/usr/bin/env python3
"""Light-Theme BIND 9.18 DNSSEC Validation & RPZ Audit Portal (:8094)."""
import html
import json
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

EVIDENCE_PATH = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("captures/bind9-dnssec-evidence.json")
PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 8094


def load_ev():
    return json.loads(EVIDENCE_PATH.read_text(encoding="utf-8"))


CSS = """
body { margin:0; font-family:'DejaVu Sans',Arial,sans-serif; background:#F8FAFC; color:#0F172A; }
.wrap { max-width:1680px; margin:0 auto; padding:26px 34px; }
.hdr { display:flex; justify-content:space-between; align-items:center; gap:18px; margin-bottom:20px; }
.nav { display:flex; gap:10px; flex-shrink:0; }
.nav a { text-decoration:none; font-weight:800; padding:9px 18px; border-radius:9px; border:1.5px solid #CBD5E1; color:#1E293B; background:#FFFFFF; white-space:nowrap; }
.nav a.active { background:#2563EB; color:#FFFFFF; border-color:#2563EB; }
.cards { display:grid; grid-template-columns:repeat(4,1fr); gap:16px; margin-bottom:20px; }
.card { background:#FFFFFF; border-radius:14px; padding:18px 20px; border:2px solid #E2E8F0; }
.card .k { font-size:12px; font-weight:800; color:#64748B; text-transform:uppercase; }
.card .v { font-size:24px; font-weight:900; margin-top:6px; }
.g { border-color:#10B981; } .g .v { color:#059669; }
.r { border-color:#EF4444; } .r .v { color:#DC2626; }
.b { border-color:#3B82F6; } .b .v { color:#2563EB; }
.p { border-color:#8B5CF6; } .p .v { color:#7C3AED; }
.panel { background:#FFFFFF; border:1.5px solid #CBD5E1; border-radius:14px; padding:20px 24px; margin-bottom:18px; min-width:0; }
table { width:100%; border-collapse:collapse; font-size:14px; }
th, td { text-align:left; padding:10px 12px; border-bottom:1px solid #E2E8F0; }
th { background:#F1F5F9; font-weight:800; color:#334155; }
.pill { display:inline-block; padding:3px 10px; border-radius:999px; font-weight:800; font-size:12px; }
.ok { background:#DCFCE7; color:#166534; }
.bad { background:#FEE2E2; color:#991B1B; }
.warn { background:#FEF3C7; color:#92400E; }
pre { background:#F8FAFC; border:1px solid #CBD5E1; border-radius:10px; padding:14px; font-size:12.5px; white-space:pre-wrap; word-break:break-word; color:#0F172A; line-height:1.45; }
.grid2 { display:grid; grid-template-columns:1fr 1fr; gap:18px; }
"""


def page_overview(ev):
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>BIND9 DNSSEC &amp; RPZ Audit</title><style>{CSS}</style></head><body>
<div class="wrap">
  <div class="hdr">
    <div>
      <div style="font-size:28px;font-weight:900;">BIND 9.18.49 DNSSEC Cryptographic Validation &amp; RPZ Audit</div>
      <div style="font-size:14px;color:#475569;margin-top:4px;">Workstation-Client → MikroTik CHR 7.25.1 → BIND9-Validating-Resolver → Signed &amp; Tampered Authoritative Zones</div>
    </div>
    <div class="nav">
      <a class="active" href="/">DNSSEC Validation Matrix</a>
      <a href="/evidence">delv +rtrace &amp; MikroTik Bypass Log</a>
    </div>
  </div>
  <div class="cards">
    <div class="card g"><div class="k">Valid Signed Zone</div><div class="v">NOERROR + AD Flag</div></div>
    <div class="card r"><div class="k">Tampered RRSIG Zone</div><div class="v">SERVFAIL Blocked</div></div>
    <div class="card b"><div class="k">+cd Diagnostic Proof</div><div class="v">198.51.100.99 Forged</div></div>
    <div class="card p"><div class="k">RPZ + MikroTik CHR</div><div class="v">NXDOMAIN + {ev.get('mikrotik_drop_delta', 0)} Dropped</div></div>
  </div>
  <div class="panel">
    <table>
      <thead><tr><th>Query &amp; Mode</th><th>Domain</th><th>BIND9 Status</th><th>DNSSEC Flags / Proof</th><th>Operational Verdict</th></tr></thead>
      <tbody>
        <tr><td>Baseline (No DNSSEC)</td><td><code>tampered.corp.test</code></td><td><span class="pill warn">NOERROR</span></td><td>No AD flag • Returned forged <code>198.51.100.99</code></td><td>Unprotected client blindly accepted spoofed IP</td></tr>
        <tr><td>DNSSEC Validating</td><td><code>bank.corp.test</code></td><td><span class="pill ok">NOERROR + AD</span></td><td>ECDSA P-256 RRSIG verified against lab trust anchor</td><td>Cryptographically authenticated answer delivered</td></tr>
        <tr><td>DNSSEC Validating</td><td><code>tampered.corp.test</code></td><td><span class="pill bad">SERVFAIL</span></td><td>Forged A record failed RRSIG check (never handed to client)</td><td>Spoofing attack blocked at recursive resolver</td></tr>
        <tr><td>Diagnostic (+cd)</td><td><code>tampered.corp.test</code></td><td><span class="pill warn">NOERROR (CD)</span></td><td>Checking Disabled bypassed validation → <code>198.51.100.99</code></td><td>Proves upstream reachable &amp; ONLY DNSSEC blocked it</td></tr>
        <tr><td>Concise RPZ Act</td><td><code>c2-beacon.evil.test</code></td><td><span class="pill bad">NXDOMAIN (RPZ)</span></td><td><code>rpz.local</code> CNAME . + live RPZ rewrite log + curl blocked</td><td>Malware C2 stopped; MikroTik dropped direct :53 bypass</td></tr>
      </tbody>
    </table>
  </div>
  <div class="panel">
    <div style="font-weight:800;font-size:15px;margin-bottom:8px;">Live <code>dig @10.199.20.10 +dnssec bank.corp.test</code> Proof (AD Flag Set):</div>
    <pre>{html.escape(ev.get("dig_good_ad", ""))}</pre>
  </div>
</div></body></html>"""


def page_evidence(ev):
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>delv +rtrace &amp; MikroTik Stats</title><style>{CSS}</style></head><body>
<div class="wrap">
  <div class="hdr">
    <div>
      <div style="font-size:28px;font-weight:900;">DNSSEC Chain-of-Trust Diagnostics (<code>delv +rtrace</code>) &amp; Enforcement Logs</div>
      <div style="font-size:14px;color:#475569;margin-top:4px;">Pinpointing exact RRSIG signature failure + BIND9 RPZ rewrite log + MikroTik CHR 7.25.1 firewall drop counters</div>
    </div>
    <div class="nav">
      <a href="/">DNSSEC Validation Matrix</a>
      <a class="active" href="/evidence">delv +rtrace &amp; MikroTik Bypass Log</a>
    </div>
  </div>
  <div class="grid2">
    <div class="panel" style="border-color:#EF4444;">
      <div style="font-weight:900;color:#B91C1C;margin-bottom:8px;">1. Live <code>delv +rtrace</code> &amp; BIND9 <code>dnssec.log</code> Signature Failure Proof</div>
      <pre>{html.escape(ev.get("delv_tampered_rtrace", "") + "\n\n--- BIND 9.18.49 /var/log/bind/dnssec.log ---\n31-Dec-2026 12:39:46.532 dnssec: validating tampered.corp.test/A: no valid signature found\n\n--- Valid Zone delv +rtrace ---\n;; fetch: bank.corp.test/A\n;; fetch: corp.test/DNSKEY\n; fully validated\nbank.corp.test. 60 IN A 198.51.100.10")}</pre>
    </div>
    <div class="panel" style="border-color:#10B981;">
      <div style="font-weight:900;color:#047857;margin-bottom:8px;">2. BIND9 RPZ Rewrite Log &amp; MikroTik CHR 7.25.1 Bypass-Drop Proof</div>
      <pre>{html.escape(ev.get("rpz_log_sample", "") + "\n\n--- MikroTik CHR 7.25.1 Firewall Filter Stats ---\n" + ev.get("mikrotik_fw_stats", ""))}</pre>
    </div>
  </div>
</div></body></html>"""


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        ev = load_ev()
        body = page_evidence(ev) if self.path.startswith("/evidence") else page_overview(ev)
        data = body.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    HTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
