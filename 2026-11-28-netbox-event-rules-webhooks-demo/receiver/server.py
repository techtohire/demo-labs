#!/usr/bin/env python3
"""
Lightweight lab-only NetBox Webhook Receiver with HMAC-SHA512 signature verification
and a clean light-theme web UI. Zero external dependencies (Python standard library only).
"""
import datetime
import hashlib
import hmac
import html
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("RECEIVER_PORT", "8086"))
SIGNING_SECRET = os.environ.get("LAB_WEBHOOK_SECRET", "lab-demo-signing-secret-2026")

EVENTS = []
LOCK = threading.Lock()
SEQ = 0


def render_html():
    with LOCK:
        items = list(EVENTS)

    cards_html = []
    if not items:
        cards_html.append(
            """
            <div class="empty-state">
              <div class="empty-title">Waiting for NetBox Webhooks...</div>
              <div class="empty-sub">Create or update a device in NetBox to trigger an Event Rule and watch the signed JSON payload arrive here.</div>
            </div>
            """
        )
    else:
        for ev in items:
            sig_status = ev["signature_status"]
            if sig_status == "VALID":
                badge = '<span class="badge badge-valid">HMAC-SHA512 SIGNATURE VALID</span>'
            elif sig_status == "INVALID":
                badge = '<span class="badge badge-invalid">HMAC-SHA512 SIGNATURE INVALID</span>'
            else:
                badge = '<span class="badge badge-unsigned">UNSIGNED (NO X-Hook-Signature)</span>'

            status_cls = "status-ok" if ev["response_code"] < 400 else "status-err"

            interesting_headers = [
                "Content-Type",
                "X-Hook-Signature",
                "X-Lab-Source",
                "X-NetBox-Event",
                "User-Agent",
                "Content-Length",
            ]
            hdr_rows = []
            for k, v in ev["headers"].items():
                if k in interesting_headers or k.lower().startswith("x-"):
                    val_disp = v if len(v) <= 78 else (v[:42] + "..." + v[-24:])
                    hdr_rows.append(
                        f"<tr><td class='hdr-k'>{html.escape(k)}</td><td class='hdr-v'>{html.escape(val_disp)}</td></tr>"
                    )
            hdr_table = "".join(hdr_rows) or "<tr><td colspan='2'>No custom headers</td></tr>"

            sig_block = ""
            if ev["received_signature"]:
                sig_block = f"""
                <div class="sig-box">
                  <div><strong>Received X-Hook-Signature:</strong> <code>{html.escape(ev['received_signature'][:36])}...{html.escape(ev['received_signature'][-16:])}</code></div>
                  <div><strong>Computed HMAC-SHA512:</strong> <code>{html.escape(ev['expected_signature'][:36])}...{html.escape(ev['expected_signature'][-16:])}</code></div>
                  <div><strong>Verification Key:</strong> <code>{html.escape(SIGNING_SECRET)}</code> (dummy lab secret) &rarr; <strong>{html.escape(sig_status)}</strong></div>
                </div>
                """

            cards_html.append(
                f"""
                <div class="event-card">
                  <div class="event-head">
                    <div class="event-meta">
                      <span class="seq">#{ev['seq']}</span>
                      <span class="method">{html.escape(ev['method'])}</span>
                      <span class="path">{html.escape(ev['path'])}</span>
                      <span class="resp-code {status_cls}">HTTP {ev['response_code']}</span>
                      {badge}
                    </div>
                    <div class="event-time">{html.escape(ev['timestamp'])}</div>
                  </div>
                  {sig_block}
                  <div class="event-grid">
                    <div class="panel">
                      <div class="panel-title">HTTP Headers</div>
                      <table class="hdr-table"><tbody>{hdr_table}</tbody></table>
                    </div>
                    <div class="panel">
                      <div class="panel-title">Rendered JSON Payload</div>
                      <pre class="json-pre">{html.escape(ev['pretty_body'])}</pre>
                    </div>
                  </div>
                </div>
                """
            )

    body_content = "\n".join(cards_html)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>NetBox Lab Webhook Receiver</title>
<style>
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0;
    font-family: "Segoe UI", -apple-system, BlinkMacSystemFont, Roboto, sans-serif;
    background: #f4f6f9;
    color: #1e293b;
  }}
  header {{
    background: #ffffff;
    border-bottom: 2px solid #e2e8f0;
    padding: 18px 32px;
    display: flex;
    align-items: center;
    justify-content: space-between;
  }}
  .brand {{ display: flex; align-items: center; gap: 14px; }}
  .brand-pill {{
    background: #0d6efd;
    color: #ffffff;
    font-weight: 700;
    font-size: 15px;
    padding: 6px 12px;
    border-radius: 6px;
    letter-spacing: 0.4px;
  }}
  h1 {{ margin: 0; font-size: 24px; color: #0f172a; }}
  .subtitle {{ font-size: 14px; color: #475569; margin-top: 2px; }}
  .actions {{ display: flex; align-items: center; gap: 12px; }}
  .stat-pill {{
    background: #eff6ff;
    border: 1px solid #bfdbfe;
    color: #1d4ed8;
    padding: 8px 14px;
    border-radius: 8px;
    font-weight: 600;
    font-size: 15px;
  }}
  .btn {{
    padding: 8px 16px;
    border-radius: 8px;
    border: 1px solid #cbd5e1;
    background: #ffffff;
    color: #0f172a;
    font-size: 14px;
    font-weight: 600;
    cursor: pointer;
    text-decoration: none;
  }}
  .btn-primary {{ background: #0d6efd; color: #fff; border-color: #0d6efd; }}
  main {{ max-width: 1780px; margin: 22px auto; padding: 0 28px 40px; }}
  .empty-state {{
    background: #ffffff;
    border: 2px dashed #cbd5e1;
    border-radius: 12px;
    padding: 60px 30px;
    text-align: center;
  }}
  .empty-title {{ font-size: 24px; font-weight: 700; color: #334155; }}
  .empty-sub {{ font-size: 16px; color: #64748b; margin-top: 10px; }}
  .event-card {{
    background: #ffffff;
    border: 1px solid #cbd5e1;
    border-radius: 12px;
    margin-bottom: 20px;
    box-shadow: 0 2px 6px rgba(15, 23, 42, 0.05);
    overflow: hidden;
  }}
  .event-head {{
    background: #f8fafc;
    border-bottom: 1px solid #e2e8f0;
    padding: 14px 20px;
    display: flex;
    justify-content: space-between;
    align-items: center;
  }}
  .event-meta {{ display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }}
  .seq {{ font-weight: 800; font-size: 18px; color: #0f172a; }}
  .method {{
    background: #0f172a;
    color: #ffffff;
    padding: 3px 9px;
    border-radius: 5px;
    font-size: 13px;
    font-weight: 700;
  }}
  .path {{ font-family: Consolas, monospace; font-size: 16px; font-weight: 600; color: #334155; }}
  .resp-code {{ padding: 3px 9px; border-radius: 5px; font-size: 13px; font-weight: 700; }}
  .status-ok {{ background: #dcfce7; color: #166534; }}
  .status-err {{ background: #fee2e2; color: #991b1b; }}
  .badge {{ padding: 4px 10px; border-radius: 6px; font-size: 13px; font-weight: 700; }}
  .badge-valid {{ background: #dcfce7; color: #15803d; border: 1px solid #86efac; }}
  .badge-invalid {{ background: #fee2e2; color: #b91c1c; border: 1px solid #fca5a5; }}
  .badge-unsigned {{ background: #fef3c7; color: #92400e; border: 1px solid #fde68a; }}
  .event-time {{ font-family: Consolas, monospace; font-size: 14px; color: #475569; }}
  .sig-box {{
    background: #f0fdf4;
    border-bottom: 1px solid #bbf7d0;
    padding: 10px 20px;
    font-size: 14px;
    color: #14532d;
    display: flex;
    flex-direction: column;
    gap: 4px;
  }}
  .sig-box code {{
    background: #ffffff;
    border: 1px solid #bbf7d0;
    padding: 1px 6px;
    border-radius: 4px;
    font-family: Consolas, monospace;
    font-size: 13px;
    color: #0f172a;
  }}
  .event-grid {{
    display: grid;
    grid-template-columns: 1fr 1.5fr;
    gap: 18px;
    padding: 16px 20px;
  }}
  .panel {{
    background: #f8fafc;
    border: 1px solid #e2e8f0;
    border-radius: 8px;
    padding: 12px 14px;
  }}
  .panel-title {{
    font-size: 13px;
    text-transform: uppercase;
    letter-spacing: 0.6px;
    font-weight: 700;
    color: #475569;
    margin-bottom: 10px;
  }}
  .hdr-table {{ width: 100%; border-collapse: collapse; font-size: 14px; }}
  .hdr-table td {{ padding: 5px 6px; border-bottom: 1px solid #e2e8f0; vertical-align: top; }}
  .hdr-k {{ font-family: Consolas, monospace; font-weight: 700; color: #0f172a; width: 38%; }}
  .hdr-v {{ font-family: Consolas, monospace; color: #334155; word-break: break-all; }}
  .json-pre {{
    margin: 0;
    background: #ffffff;
    border: 1px solid #e2e8f0;
    border-radius: 6px;
    padding: 12px;
    font-family: Consolas, "Courier New", monospace;
    font-size: 14px;
    line-height: 1.45;
    color: #0f172a;
    overflow-x: auto;
    max-height: 440px;
  }}
</style>
</head>
<body>
  <header>
    <div class="brand">
      <div class="brand-pill">LAB RECEIVER</div>
      <div>
        <h1>NetBox Webhook Receiver</h1>
        <div class="subtitle">Listening on <code>/webhook</code> &middot; HMAC-SHA512 Verification Enabled &middot; Local Lab Network Only</div>
      </div>
    </div>
    <div class="actions">
      <div class="stat-pill">Received Events: {len(items)}</div>
      <a class="btn btn-primary" href="/">Refresh</a>
      <form method="POST" action="/clear" style="margin:0;">
        <button class="btn" type="submit">Clear Log</button>
      </form>
    </div>
  </header>
  <main>
    {body_content}
  </main>
</body>
</html>"""


class WebhookHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        print(f"[receiver] {self.address_string()} - {fmt % args}", flush=True)

    def do_GET(self):
        if self.path == "/api/events":
            with LOCK:
                payload = json.dumps(EVENTS, indent=2).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return

        if self.path == "/health":
            payload = b'{"status":"ok"}'
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(payload)
            return

        page = render_html().encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(page)))
        self.end_headers()
        self.wfile.write(page)

    def do_POST(self):
        global SEQ
        if self.path == "/clear":
            with LOCK:
                EVENTS.clear()
                SEQ = 0
            self.send_response(303)
            self.send_header("Location", "/")
            self.end_headers()
            return

        length = int(self.headers.get("Content-Length", "0"))
        raw_bytes = self.rfile.read(length) if length > 0 else b""
        raw_text = raw_bytes.decode("utf-8", errors="replace")

        try:
            parsed = json.loads(raw_text) if raw_text.strip() else {}
            pretty_body = json.dumps(parsed, indent=2)
        except Exception:
            pretty_body = raw_text

        received_sig = self.headers.get("X-Hook-Signature", "")
        expected_sig = hmac.new(
            SIGNING_SECRET.encode("utf-8"),
            raw_bytes,
            hashlib.sha512,
        ).hexdigest()

        if not received_sig:
            sig_status = "UNSIGNED"
        elif hmac.compare_digest(received_sig.lower(), expected_sig.lower()):
            sig_status = "VALID"
        else:
            sig_status = "INVALID"

        response_code = 500 if self.path.startswith("/webhook/fail") else 200

        with LOCK:
            SEQ += 1
            entry = {
                "seq": SEQ,
                "timestamp": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
                "method": "POST",
                "path": self.path,
                "headers": dict(self.headers.items()),
                "pretty_body": pretty_body,
                "received_signature": received_sig,
                "expected_signature": expected_sig,
                "signature_status": sig_status,
                "response_code": response_code,
            }
            EVENTS.insert(0, entry)
            del EVENTS[50:]

        resp = json.dumps(
            {"status": "error" if response_code >= 500 else "received", "seq": entry["seq"], "signature": sig_status}
        ).encode("utf-8")
        self.send_response(response_code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(resp)))
        self.end_headers()
        self.wfile.write(resp)


if __name__ == "__main__":
    server = ThreadingHTTPServer(("0.0.0.0", PORT), WebhookHandler)
    print(f"[receiver] Listening on 0.0.0.0:{PORT} (HMAC-SHA512 secret configured)", flush=True)
    server.serve_forever()
