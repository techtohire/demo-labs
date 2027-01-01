#!/usr/bin/env python3
"""Light-Theme MikroTik RouterOS 7.25.1 OSPF & Native BFD Convergence Benchmark Portal (:8095)."""
import html
import json
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

EVIDENCE_PATH = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("captures/mikrotik-bfd-evidence.json")
PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 8095


def load_ev():
    return json.loads(EVIDENCE_PATH.read_text(encoding="utf-8"))


CSS = """
body { margin:0; font-family:'DejaVu Sans',Arial,sans-serif; background:#F8FAFC; color:#0F172A; }
.wrap { max-width:1680px; margin:0 auto; padding:26px 34px; }
.hdr { display:flex; justify-content:space-between; align-items:center; gap:18px; margin-bottom:20px; }
.nav { display:flex; gap:10px; flex-shrink:0; }
.nav a { text-decoration:none; font-weight:800; padding:9px 16px; border-radius:9px; border:1.5px solid #CBD5E1; color:#1E293B; background:#FFFFFF; white-space:nowrap; flex-shrink:0; }
.nav a.active { background:#2563EB; color:#FFFFFF; border-color:#2563EB; }
.cards { display:grid; grid-template-columns:repeat(4,1fr); gap:16px; margin-bottom:20px; }
.card { background:#FFFFFF; border-radius:14px; padding:18px 20px; border:2px solid #E2E8F0; }
.card .k { font-size:12px; font-weight:800; color:#64748B; text-transform:uppercase; }
.card .v { font-size:24px; font-weight:900; margin-top:6px; }
.r { border-color:#EF4444; } .r .v { color:#DC2626; }
.g { border-color:#10B981; } .g .v { color:#059669; }
.b { border-color:#3B82F6; } .b .v { color:#2563EB; }
.p { border-color:#8B5CF6; } .p .v { color:#7C3AED; }
.panel { background:#FFFFFF; border:1.5px solid #CBD5E1; border-radius:14px; padding:20px 24px; margin-bottom:18px; min-width:0; }
table { width:100%; border-collapse:collapse; font-size:14px; }
th, td { text-align:left; padding:10px 12px; border-bottom:1px solid #E2E8F0; }
th { background:#F1F5F9; font-weight:800; color:#334155; }
.pill { display:inline-block; padding:3px 10px; border-radius:999px; font-weight:800; font-size:12px; }
.ok { background:#DCFCE7; color:#166534; }
.bad { background:#FEE2E2; color:#991B1B; }
pre { background:#F8FAFC; border:1px solid #CBD5E1; border-radius:10px; padding:14px; font-size:12.5px; overflow-x:auto; color:#0F172A; line-height:1.45; white-space:pre-wrap; word-break:break-word; }
.grid2 { display:grid; grid-template-columns:1.25fr 0.75fr; gap:18px; }
"""


def page_overview(ev):
    nobfd_s = ev.get("nobfd_outage_sec", 0.0)
    bfd_ms = ev.get("bfd_outage_ms", 0.0)
    speedup = round((nobfd_s * 1000.0) / max(bfd_ms, 1.0), 1)
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>MikroTik CHR OSPF + BFD Benchmark</title><style>{CSS}</style></head><body>
<div class="wrap">
  <div class="hdr">
    <div>
      <div style="font-size:28px;font-weight:900;">MikroTik RouterOS 7.25.1 Underlay Dual-WAN OSPF &amp; Native BFD Benchmark</div>
      <div style="font-size:14px;color:#475569;margin-top:4px;">True Silent L2 Carrier Blackhole on ISP-Primary (ether1 running=yes) — Default OSPF Dead Timer vs Native BFD</div>
    </div>
    <div class="nav">
      <a class="active" href="/">Measured Convergence Benchmark</a>
      <a href="/sessions">RouterOS 7 BFD &amp; OSPF Proof</a>
    </div>
  </div>
  <div class="cards">
    <div class="card r"><div class="k">Run 1: Default OSPF (No BFD)</div><div class="v">{nobfd_s:.2f} s ({ev.get('nobfd_lost_pings', 0)} lost)</div></div>
    <div class="card g"><div class="k">Run 2: RouterOS 7 BFD</div><div class="v">{bfd_ms:.0f} ms ({ev.get('bfd_lost_pings', 0)} lost)</div></div>
    <div class="card b"><div class="k">Measured Improvement</div><div class="v">{speedup}× Faster</div></div>
    <div class="card p"><div class="k">Failback &amp; ECMP Restore</div><div class="v">{ev.get('failback_lost_pings', 0)} Lost Pings</div></div>
  </div>
  <div class="panel">
    <table>
      <thead><tr><th>Test Phase</th><th>Fault Injected</th><th>MT-Branch-R1 ether1 Carrier</th><th>Measured Outage</th><th>Lost Pings (5 Hz)</th></tr></thead>
      <tbody>
        <tr><td>Run 1 — OSPF Default (No BFD)</td><td>Silent L2 bridge drop on <code>ISP-Primary</code></td><td><span class="pill bad">UP (running=yes)</span></td><td><strong>{nobfd_s:.2f} seconds</strong></td><td>{ev.get('nobfd_lost_pings', 0)} packets</td></tr>
        <tr><td>Run 2 — OSPF + Native BFD (300ms×3)</td><td>Identical silent L2 drop on <code>ISP-Primary</code></td><td><span class="pill bad">UP (running=yes)</span></td><td><strong>{bfd_ms:.0f} milliseconds</strong></td><td>{ev.get('bfd_lost_pings', 0)} packets</td></tr>
        <tr><td>Run 3 — Clean Recovery &amp; ECMP</td><td><code>ISP-Primary</code> bridge restored</td><td><span class="pill ok">UP (Both BFD Up)</span></td><td><strong>{ev.get('failback_outage_ms', 0.0):.0f} milliseconds</strong></td><td>{ev.get('failback_lost_pings', 0)} packets</td></tr>
      </tbody>
    </table>
  </div>
  <div class="panel">
    <div style="font-weight:800;font-size:15px;margin-bottom:8px;">Live <code>/routing/bfd/session/print</code> on MT-Branch-R1 (RouterOS 7.25.1):</div>
    <pre>{html.escape(ev.get("mt_bfd_sessions", ""))}</pre>
  </div>
</div></body></html>"""


def page_sessions(ev):
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>RouterOS 7 OSPF &amp; ECMP State</title><style>{CSS}</style></head><body>
<div class="wrap">
  <div class="hdr">
    <div>
      <div style="font-size:28px;font-weight:900;">RouterOS 7.25.1 OSPF Neighbors &amp; Symmetric ECMP Routing Table</div>
      <div style="font-size:14px;color:#475569;margin-top:4px;">Live control-plane proof captured directly from MT-Branch-R1 after BFD enablement and symmetric ECMP rollback</div>
    </div>
    <div class="nav">
      <a href="/">Measured Convergence Benchmark</a>
      <a class="active" href="/sessions">RouterOS 7 BFD &amp; OSPF Proof</a>
    </div>
  </div>
  <div class="grid2">
    <div class="panel" style="border-color:#2563EB;">
      <div style="font-weight:900;color:#1D4ED8;margin-bottom:8px;">1. Live <code>/routing/ospf/neighbor/print</code> (Both WANs Full)</div>
      <pre>{html.escape(ev.get("mt_ospf_neighbors", ""))}</pre>
    </div>
    <div class="panel" style="border-color:#10B981;">
      <div style="font-weight:900;color:#047857;margin-bottom:8px;">2. Live <code>/ip/route/print where dst-address=10.70.20.0/24</code> (ECMP)</div>
      <pre>{html.escape(ev.get("mt_ecmp_routes", ""))}</pre>
    </div>
  </div>
</div></body></html>"""


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        ev = load_ev()
        body = page_sessions(ev) if self.path.startswith("/sessions") else page_overview(ev)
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
