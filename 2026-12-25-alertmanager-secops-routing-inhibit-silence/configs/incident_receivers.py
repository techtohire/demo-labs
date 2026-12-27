#!/usr/bin/env python3
"""Dual SOC Incident Webhook Receiver: P0 Pager (:9101) and Triage Queue (:9102)."""
import http.server
import json
import threading
import time


def make_handler(log_file: str, channel: str):
    class HookHandler(http.server.BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            return

        def do_POST(self):
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length).decode("utf-8", errors="ignore")
            try:
                body = json.loads(raw)
            except Exception:
                body = {"raw": raw}
            rec = {
                "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                "channel": channel,
                "receiver": body.get("receiver"),
                "status": body.get("status"),
                "alert_count": len(body.get("alerts", [])),
                "alerts": [
                    {
                        "alertname": a.get("labels", {}).get("alertname"),
                        "severity": a.get("labels", {}).get("severity"),
                        "zone": a.get("labels", {}).get("zone"),
                        "service": a.get("labels", {}).get("service"),
                    }
                    for a in body.get("alerts", [])
                ],
            }
            with open(log_file, "a") as fh:
                fh.write(json.dumps(rec) + "\n")
            resp = b'{"status":"received"}\n'
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(resp)))
            self.end_headers()
            self.wfile.write(resp)

    return HookHandler


def run_srv(port: int, log_file: str, channel: str):
    srv = http.server.ThreadingHTTPServer(("0.0.0.0", port), make_handler(log_file, channel))
    srv.serve_forever()


if __name__ == "__main__":
    t1 = threading.Thread(target=run_srv, args=(9101, "/tmp/p0_webhooks.jsonl", "p0-pager"), daemon=True)
    t2 = threading.Thread(target=run_srv, args=(9102, "/tmp/triage_webhooks.jsonl", "triage-queue"), daemon=True)
    t1.start()
    t2.start()
    t1.join()
    t2.join()
