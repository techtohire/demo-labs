#!/usr/bin/env python3
"""Light-Theme Cisco pyATS / Genie Pre/Post-Change Operational Diff Portal (:8096)."""
import html
import json
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

EVIDENCE_PATH = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("captures/pyats-diff-evidence.json")
PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 8096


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
.r { border-color:#EF4444; } .r .v { color:#DC2626; }
.g { border-color:#10B981; } .g .v { color:#059669; }
.b { border-color:#3B82F6; } .b .v { color:#2563EB; }
.p { border-color:#8B5CF6; } .p .v { color:#7C3AED; }
.panel { background:#FFFFFF; border:1.5px solid #CBD5E1; border-radius:14px; padding:20px 24px; margin-bottom:18px; min-width:0; }
pre { background:#F8FAFC; border:1px solid #CBD5E1; border-radius:10px; padding:14px; font-size:12.5px; white-space:pre-wrap; word-break:break-word; color:#0F172A; line-height:1.45; }
.grid2 { display:grid; grid-template-columns:1fr 1fr; gap:18px; }
"""


def page_fail(ev):
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>pyATS Change Gate — FAIL Diff</title><style>{CSS}</style></head><body>
<div class="wrap">
  <div class="hdr">
    <div>
      <div style="font-size:28px;font-weight:900;">Cisco pyATS 26.11 Change Gate — Silent 1-Line ECMP Loss Caught!</div>
      <div style="font-size:14px;color:#475569;margin-top:4px;">3× Cisco IOSv 15.9.3-M12 + Arista cEOS 4.37.0F • Host-A Ping Passed 0% Loss While genie diff Caught Lost OSPF Neighbor &amp; ECMP Path!</div>
    </div>
    <div class="nav">
      <a class="active" href="/">RED FAIL Diff (Pre vs Post)</a>
      <a href="/rollback">GREEN PASS Rollback (0 Diff)</a>
    </div>
  </div>
  <div class="cards">
    <div class="card b"><div class="k">Host-A Ping After 1-Line Bug</div><div class="v">0% Loss (Masked!)</div></div>
    <div class="card r"><div class="k">pyATS Change Gate</div><div class="v">FAIL (Exit Code 1)</div></div>
    <div class="card r"><div class="k">Dist-1 OSPF Neighbors</div><div class="v">2 Full → 1 Full</div></div>
    <div class="card r"><div class="k">10.205.20.0/24 Next-Hops</div><div class="v">2 ECMP → 1 Path</div></div>
  </div>
  <div class="grid2">
    <div class="panel" style="border-color:#EF4444;">
      <div style="font-weight:900;color:#B91C1C;margin-bottom:8px;">1. Live <code>genie diff</code> — Dist-1 OSPF Neighbor Loss</div>
      <pre>{html.escape(ev.get("diff_ospf", "")[:1800])}</pre>
    </div>
    <div class="panel" style="border-color:#EF4444;">
      <div style="font-weight:900;color:#B91C1C;margin-bottom:8px;">2. Live <code>genie diff</code> — Dist-1 Missing ECMP Next-Hop</div>
      <pre>{html.escape(ev.get("diff_routing", "")[:1800])}</pre>
    </div>
  </div>
</div></body></html>"""


def page_pass(ev):
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>pyATS Change Gate — PASS Rollback</title><style>{CSS}</style></head><body>
<div class="wrap">
  <div class="hdr">
    <div>
      <div style="font-size:28px;font-weight:900;">Post-Rollback Operational Verification — 0 Regressions (PASS)</div>
      <div style="font-size:14px;color:#475569;margin-top:4px;">After removing <code>passive-interface GigabitEthernet0/1</code> on Core-2, genie diff proves 100% ECMP &amp; OSPF parity</div>
    </div>
    <div class="nav">
      <a href="/">RED FAIL Diff (Pre vs Post)</a>
      <a class="active" href="/rollback">GREEN PASS Rollback (0 Diff)</a>
    </div>
  </div>
  <div class="cards">
    <div class="card g"><div class="k">pyATS Change Gate</div><div class="v">PASS (Exit Code 0)</div></div>
    <div class="card g"><div class="k">Unexpected Diffs</div><div class="v">0 Regressions</div></div>
    <div class="card g"><div class="k">Dist-1 OSPF Neighbors</div><div class="v">2 Full Restored</div></div>
    <div class="card g"><div class="k">10.205.20.0/24 ECMP</div><div class="v">2 Active Paths</div></div>
  </div>
  <div class="panel" style="border-color:#10B981;">
    <div style="font-weight:900;color:#047857;margin-bottom:8px;">Live <code>change_gate.py --pre snapshots/pre --post snapshots/rollback</code> Output:</div>
    <pre>{html.escape(ev.get("rollback_gate_output", "") + "\n\n--- Dist-1 Restored 2-Way ECMP Route ---\n" + ev.get("dist1_restored_route", ""))}</pre>
  </div>
</div></body></html>"""


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        ev = load_ev()
        body = page_pass(ev) if self.path.startswith("/rollback") else page_fail(ev)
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
