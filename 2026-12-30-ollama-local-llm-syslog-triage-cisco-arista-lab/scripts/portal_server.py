#!/usr/bin/env python3
"""
Light-Theme Syslog Triage vs Device Ground-Truth Verification Portal (:8089).
Reads the real JSON report produced by triage_and_verify.py plus post-remediation recovery JSON.
"""
import html
import http.server
import json
import sys
from pathlib import Path

REPORT_PATH = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("captures/triage-report.json")
RECOVERY_PATH = Path(sys.argv[2]) if len(sys.argv) > 2 else Path("captures/recovery-report.json")
PORT = int(sys.argv[3]) if len(sys.argv) > 3 else 8089


def render_triage_page() -> str:
    data = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
    cards = []
    for v in data.get("verifications", []):
        verdict = v.get("verdict", "UNVERIFIED")
        is_ref = "REFUTED" in verdict
        border = "#DC2626" if is_ref else "#059669"
        bg = "#FEF2F2" if is_ref else "#ECFDF5"
        badge_bg = "#DC2626" if is_ref else "#059669"
        checks_html = "".join(
            f"<pre style='background:#F8FAFC;border:1px solid #CBD5E1;border-radius:8px;padding:10px;font-size:12px;overflow-x:auto;margin:6px 0;color:#0F172A;'>{html.escape(c)}</pre>"
            for c in v.get("live_checks", [])
        )
        cards.append(f"""
        <div style="background:#FFFFFF;border:2px solid {border};border-radius:14px;padding:16px 20px;margin-bottom:16px;">
          <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
            <span style="font-weight:900;font-size:17px;color:#0F172A;">{html.escape(v['incident_id'])} • {html.escape(v.get('protocol',''))}</span>
            <span style="background:{badge_bg};color:#FFFFFF;font-weight:800;font-size:13px;padding:5px 14px;border-radius:999px;">{html.escape(verdict)}</span>
          </div>
          <div style="background:{bg};padding:10px 14px;border-radius:8px;font-size:14px;font-weight:700;color:#0F172A;margin-bottom:8px;">LLM Claim: {html.escape(v['claim'])}</div>
          <div style="font-size:13px;color:#334155;margin-bottom:8px;"><b>Ground-Truth Analysis:</b> {html.escape(v['explanation'])}</div>
          {checks_html}
        </div>""")

    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>Ollama Syslog Triage vs Device Ground Truth</title></head>
<body style="margin:0;padding:24px 32px;background:#F8FAFC;color:#0F172A;font-family:'DejaVu Sans',Arial,sans-serif;">
  <div style="display:flex;justify-content:space-between;align-items:center;border-bottom:2px solid #CBD5E1;padding-bottom:14px;margin-bottom:18px;">
    <div>
      <div style="font-size:26px;font-weight:900;color:#0F172A;">Ollama Syslog Triage vs Live Cisco &amp; Arista Ground Truth</div>
      <div style="font-size:14px;color:#475569;margin-top:4px;">Self-Hosted Open-Source LLM (No Third-Party Cloud LLM API) • Model: <b>{html.escape(data.get('ollama_model',''))}</b> • Inference: <b>{data.get('ollama_latency_ms','')} ms</b></div>
    </div>
    <div style="display:flex;gap:12px;">
      <div style="background:#EFF6FF;border:1.5px solid #2563EB;border-radius:10px;padding:8px 16px;text-align:center;">
        <div style="font-size:11px;font-weight:800;color:#1D4ED8;">RAW SYSLOGS</div>
        <div style="font-size:22px;font-weight:900;">{data.get('raw_syslog_count',0)}</div>
      </div>
      <div style="background:#F5F3FF;border:1.5px solid #7C3AED;border-radius:10px;padding:8px 16px;text-align:center;">
        <div style="font-size:11px;font-weight:800;color:#6D28D9;">DEDUP PATTERNS</div>
        <div style="font-size:22px;font-weight:900;">{data.get('deduped_pattern_count',0)}</div>
      </div>
      <div style="background:#ECFDF5;border:1.5px solid #059669;border-radius:10px;padding:8px 16px;text-align:center;">
        <div style="font-size:11px;font-weight:800;color:#047857;">INCIDENT GROUPS</div>
        <div style="font-size:22px;font-weight:900;">{len(data.get('triage',{}).get('incidents',[]))}</div>
      </div>
    </div>
  </div>
  {''.join(cards)}
</body></html>"""


def render_recovery_page() -> str:
    rec = json.loads(RECOVERY_PATH.read_text(encoding="utf-8"))
    rows = ""
    for item in rec.get("checks", []):
        rows += f"""<tr>
          <td style="padding:12px;border-bottom:1px solid #E2E8F0;font-weight:800;">{html.escape(item['check'])}</td>
          <td style="padding:12px;border-bottom:1px solid #E2E8F0;color:#DC2626;font-weight:700;">{html.escape(item['before'])}</td>
          <td style="padding:12px;border-bottom:1px solid #E2E8F0;color:#059669;font-weight:800;">{html.escape(item['after'])}</td>
          <td style="padding:12px;border-bottom:1px solid #E2E8F0;"><span style="background:#059669;color:#FFFFFF;font-weight:800;padding:4px 12px;border-radius:999px;font-size:12px;">RECOVERED</span></td>
        </tr>"""
    return f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>Post-Remediation Recovery Verification</title></head>
<body style="margin:0;padding:28px 36px;background:#F8FAFC;color:#0F172A;font-family:'DejaVu Sans',Arial,sans-serif;">
  <div style="border-bottom:2px solid #059669;padding-bottom:14px;margin-bottom:22px;">
    <div style="font-size:28px;font-weight:900;color:#0F172A;">Post-Remediation Live Control-Plane &amp; Data-Plane Recovery</div>
    <div style="font-size:15px;color:#475569;margin-top:4px;">Verified Across Cisco-Core-1 (IOSv 15.9.3), Arista-Dist-2 (cEOS 4.37.0F) &amp; Cisco-Branch-3 (IOSv 15.9.3)</div>
  </div>
  <table style="width:100%;border-collapse:collapse;background:#FFFFFF;border:2px solid #CBD5E1;border-radius:12px;overflow:hidden;">
    <thead>
      <tr style="background:#EFF6FF;text-align:left;color:#1E3A8A;">
        <th style="padding:14px;">Verification Check</th>
        <th style="padding:14px;">During Dual-Fault Outage</th>
        <th style="padding:14px;">After Verified Remediation</th>
        <th style="padding:14px;">Status</th>
      </tr>
    </thead>
    <tbody>{rows}</tbody>
  </table>
  <div style="margin-top:20px;background:#FFFFFF;border:2px solid #CBD5E1;border-radius:12px;padding:16px;">
    <div style="font-weight:900;font-size:15px;color:#0F172A;margin-bottom:8px;">Live Post-Fix Evidence Snapshot</div>
    <pre style="background:#F8FAFC;border:1px solid #CBD5E1;border-radius:8px;padding:12px;font-size:12.5px;color:#0F172A;overflow-x:auto;">{html.escape(rec.get('raw_evidence',''))}</pre>
  </div>
</body></html>"""


class Handler(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        body = render_recovery_page() if self.path.startswith("/recovery") else render_triage_page()
        b = body.encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    http.server.HTTPServer(("127.0.0.1", PORT), Handler).serve_forever()
