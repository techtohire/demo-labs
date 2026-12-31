#!/usr/bin/env python3
"""Light-Theme WireGuard Dual-WAN Failover & Encryption Audit Portal (:8091)."""
import html
import http.server
import json
import socketserver
import sys
from pathlib import Path

EVIDENCE_PATH = Path(sys.argv[1])
PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 8091


def render_page(path: str) -> str:
    ev = json.loads(EVIDENCE_PATH.read_text(encoding="utf-8"))
    cut = ev.get("failover_cut", {})
    res = ev.get("failback_restore", {})
    wg = ev.get("wg_transfer", {})

    if path == "/encryption":
        body = f"""
        <div class="grid">
          <div class="card border-blue">
            <div class="tag blue">ISP-PRIMARY WIRE (eth3 • Cisco IOSv)</div>
            <h2>Encrypted WireGuard UDP :51820</h2>
            <p>Zero cleartext ICMP headers visible on the primary ISP transit link — only opaque ChaCha20-Poly1305 WireGuard transport frames between <code>198.51.100.6:51820</code> and <code>198.51.100.2:51820</code>.</p>
            <pre>{html.escape(ev.get("tcpdump_wg0", ""))}</pre>
          </div>
          <div class="card border-green">
            <div class="tag green">ISP-BACKUP WIRE (eth4 • Arista cEOS)</div>
            <h2>Encrypted WireGuard UDP :51821</h2>
            <p>After cutting Cisco ISP-Primary Gi0/0, BFD+OSPF automatically shifted site traffic onto <code>wg1</code> over Arista ISP-Backup using encrypted UDP :51821 frames between <code>203.0.113.6:51821</code> and <code>203.0.113.2:51821</code>.</p>
            <pre>{html.escape(ev.get("tcpdump_wg1", ""))}</pre>
          </div>
        </div>
        <div class="card border-slate" style="margin-top:18px;">
          <div class="tag slate">AUTOMATIC FAILBACK VERIFICATION (ISP-PRIMARY RESTORED)</div>
          <h2>Primary Tunnel Preemption: wg1 → wg0 (OSPF Cost 10 vs 100)</h2>
          <p>Restoring Cisco ISP-Primary Gi0/0 brought <code>wg0</code> handshake, BFD (<code>up</code>), and OSPF (<code>Full</code>) back online automatically — measured failback gap: <strong>{res.get("contiguous_lost_pings", 0)} lost pings ({res.get("measured_outage_ms", 0)} ms)</strong>, avg RTT <strong>{res.get("avg_rtt_ms", 0)} ms</strong>.</p>
          <pre>{html.escape(ev.get("route_after_failback", ""))}</pre>
        </div>"""
    else:
        body = f"""
        <div class="metrics">
          <div class="mcard border-red">
            <div class="mlbl">MEASURED ISP-CUT FAILOVER</div>
            <div class="mval">{cut.get("measured_outage_ms", 0)} ms</div>
            <div class="msub">{cut.get("contiguous_lost_pings", 0)} lost pings @ 5 Hz (seq {cut.get("gap_between_seq", [0,0])[0]} → {cut.get("gap_between_seq", [0,0])[1]})</div>
          </div>
          <div class="mcard border-green">
            <div class="mlbl">MEASURED FAILBACK GAP</div>
            <div class="mval">{res.get("measured_outage_ms", 0)} ms</div>
            <div class="msub">{res.get("contiguous_lost_pings", 0)} lost pings • OSPF Cost 10 preempted cleanly</div>
          </div>
          <div class="mcard border-blue">
            <div class="mlbl">BFD DETECTION TIMER</div>
            <div class="mval">300 ms × 3</div>
            <div class="msub">Inside encrypted wg0 &amp; wg1 (replaces 40s OSPF Dead)</div>
          </div>
          <div class="mcard border-amber">
            <div class="mlbl">TUNNEL CRYPTO</div>
            <div class="mval">Curve25519</div>
            <div class="msub">WireGuard UDP :51820 (Pri) / :51821 (Bak)</div>
          </div>
        </div>
        <div class="card border-slate" style="margin-top:18px;">
          <div class="tag blue">LIVE WIREGUARD TRANSFER COUNTERS (VyOS-Branch)</div>
          <h2>Proof of Data-Plane Shift: wg0 (ISP-Primary) → wg1 (ISP-Backup) → wg0</h2>
          <table>
            <thead><tr><th>Phase</th><th>Active Route</th><th>wg0 TX/RX Bytes (ISP-Primary)</th><th>wg1 TX/RX Bytes (ISP-Backup)</th><th>BFD State</th></tr></thead>
            <tbody>
              <tr><td><strong>1. Normal Primary</strong></td><td><span class="pill green">via wg0 (cost 10)</span></td><td>{html.escape(wg.get("normal_wg0", ""))}</td><td>{html.escape(wg.get("normal_wg1", ""))}</td><td>wg0 UP / wg1 UP</td></tr>
              <tr><td><strong>2. ISP-Primary Cut</strong></td><td><span class="pill amber">via wg1 (cost 100)</span></td><td>{html.escape(wg.get("failover_wg0", ""))} (frozen)</td><td><strong>{html.escape(wg.get("failover_wg1", ""))} (climbing!)</strong></td><td>wg0 DOWN / wg1 UP</td></tr>
              <tr><td><strong>3. Primary Restored</strong></td><td><span class="pill green">via wg0 (cost 10)</span></td><td><strong>{html.escape(wg.get("failback_wg0", ""))} (resumed!)</strong></td><td>{html.escape(wg.get("failback_wg1", ""))}</td><td>wg0 UP / wg1 UP</td></tr>
            </tbody>
          </table>
        </div>"""

    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>VyOS 1.5 WireGuard Dual-WAN Failover Audit</title>
<style>
*{{box-sizing:border-box;margin:0;padding:0}}
body{{font-family:Inter,Segoe UI,Arial,sans-serif;background:#F8FAFC;color:#0F172A;padding:28px 42px}}
.hdr{{display:flex;justify-content:space-between;align-items:center;border-bottom:2px solid #E2E8F0;padding-bottom:16px;margin-bottom:22px}}
.hdr h1{{font-size:28px;font-weight:900;color:#0F172A}}
.hdr .sub{{font-size:14px;color:#475569;margin-top:4px}}
.nav a{{display:inline-block;padding:8px 16px;border-radius:8px;text-decoration:none;font-weight:700;font-size:14px;margin-left:8px;background:#EFF6FF;color:#1D4ED8;border:1.5px solid #93C5FD}}
.nav a.active{{background:#1D4ED8;color:#FFFFFF}}
.metrics{{display:grid;grid-template-columns:repeat(4,1fr);gap:16px}}
.mcard{{background:#FFFFFF;border-radius:12px;padding:18px 20px;border:2px solid #CBD5E1}}
.mlbl{{font-size:12px;font-weight:900;color:#64748B;letter-spacing:.6px}}
.mval{{font-size:30px;font-weight:900;color:#0F172A;margin-top:6px}}
.msub{{font-size:13px;color:#475569;margin-top:6px}}
.grid{{display:grid;grid-template-columns:1fr 1fr;gap:18px}}
.card{{background:#FFFFFF;border-radius:12px;padding:20px 24px;border:2px solid #CBD5E1}}
.card h2{{font-size:20px;font-weight:800;margin:8px 0 10px}}
.card p{{font-size:14px;color:#334155;line-height:1.5;margin-bottom:12px}}
.tag{{display:inline-block;font-size:11px;font-weight:900;padding:4px 10px;border-radius:999px;letter-spacing:.5px}}
.tag.blue{{background:#DBEAFE;color:#1E40AF}} .tag.green{{background:#DCFCE7;color:#166534}} .tag.slate{{background:#E2E8F0;color:#334155}}
.border-blue{{border-color:#3B82F6}} .border-green{{border-color:#16A34A}} .border-red{{border-color:#DC2626}} .border-amber{{border-color:#D97706}} .border-slate{{border-color:#94A3B8}}
table{{width:100%;border-collapse:collapse;margin-top:10px;font-size:14px}}
th,td{{text-align:left;padding:11px 14px;border-bottom:1px solid #E2E8F0}}
th{{background:#F1F5F9;font-weight:800;color:#334155}}
.pill{{display:inline-block;padding:4px 10px;border-radius:999px;font-weight:800;font-size:12px}}
.pill.green{{background:#DCFCE7;color:#15803D}} .pill.amber{{background:#FEF3C7;color:#B45309}}
pre{{background:#F8FAFC;border:1.5px solid #CBD5E1;border-radius:8px;padding:14px;font-size:12.5px;line-height:1.45;overflow-x:auto;color:#0F172A;font-family:'DejaVu Sans Mono',monospace}}
</style></head><body>
  <div class="hdr">
    <div><h1>VyOS 1.5 WireGuard Dual-WAN Failover Audit</h1><div class="sub">VyOS-HQ + VyOS-Branch • Cisco IOSv (ISP-Primary) + Arista cEOS (ISP-Backup) • OSPF + BFD Over WireGuard</div></div>
    <div class="nav"><a href="/" class="{'active' if path != '/encryption' else ''}">Failover &amp; Counters</a><a href="/encryption" class="{'active' if path == '/encryption' else ''}">Wire Encryption &amp; Failback</a></div>
  </div>
  {body}
</body></html>"""


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        html_out = render_page(self.path).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(html_out)))
        self.end_headers()
        self.wfile.write(html_out)
    def log_message(self, fmt, *args):
        pass


if __name__ == "__main__":
    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.TCPServer(("127.0.0.1", PORT), Handler) as httpd:
        httpd.serve_forever()
