#!/usr/bin/env python3
"""NetOps Config Viewer - Deliberately vulnerable local lab target (127.0.0.1 only).

Vulnerable mode (SAFE_CONFIG_MODE=false):
  GET /config?file=<name> joins CONFIG_DIR + name without path validation,
  allowing directory traversal such as ../sensitive_notice.txt.

Fixed mode (SAFE_CONFIG_MODE=true):
  Enforces an allowlist from devices.json and canonical Path.resolve()
  confinement inside CONFIG_DIR, returning HTTP 403 on traversal attempts.
"""

from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import html
import json
import os
from pathlib import Path
from urllib.parse import parse_qs, urlparse

DATA_DIR = Path(os.environ.get("DATA_DIR", "/app/data"))
CONFIG_DIR = DATA_DIR / "configs"
DEVICES_FILE = DATA_DIR / "devices.json"
LOG_FILE = Path(os.environ.get("ACCESS_LOG", "/app/logs/access.log"))
SAFE_CONFIG_MODE = os.environ.get("SAFE_CONFIG_MODE", "false").lower() in (
    "1",
    "true",
    "yes",
    "on",
)
PORT = int(os.environ.get("PORT", "8080"))


def load_devices():
    with DEVICES_FILE.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def allowed_config_files():
    data = load_devices()
    return {d["config_file"] for d in data.get("devices", []) if "config_file" in d}


def log_access(method: str, raw_path: str, status: int, detail: str = "") -> None:
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    line = (
        f"{ts} method={method} path={raw_path} status={status} "
        f"safe_mode={str(SAFE_CONFIG_MODE).lower()}"
    )
    if detail:
        line += f" detail={detail}"
    print(line, flush=True)
    try:
        LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
        with LOG_FILE.open("a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except OSError:
        pass


class NetOpsHandler(BaseHTTPRequestHandler):
    server_version = "NetOpsConfigViewer/1.0"

    def log_message(self, format, *args):
        # Suppress default stderr format; we use structured log_access().
        return

    def _send(self, status: int, body: bytes, content_type: str, detail: str = ""):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        log_access(self.command, self.path, status, detail)

    def do_GET(self):
        parsed = urlparse(self.path)
        route = parsed.path

        if route == "/health":
            payload = json.dumps(
                {"status": "ok", "safe_config_mode": SAFE_CONFIG_MODE}
            ).encode("utf-8")
            self._send(200, payload, "application/json; charset=utf-8")
            return

        if route == "/devices":
            payload = DEVICES_FILE.read_bytes()
            self._send(200, payload, "application/json; charset=utf-8")
            return

        if route == "/":
            data = load_devices()
            mode_label = "HARDENED (allowlist + path confinement)" if SAFE_CONFIG_MODE else "VULNERABLE (unvalidated file path)"
            badge_bg = "#e6f4ea" if SAFE_CONFIG_MODE else "#fce8e6"
            badge_fg = "#137333" if SAFE_CONFIG_MODE else "#c5221f"
            rows = []
            for dev in data.get("devices", []):
                cfg = html.escape(dev["config_file"])
                rows.append(
                    f"<tr>"
                    f"<td>{html.escape(dev['id'])}</td>"
                    f"<td>{html.escape(dev['hostname'])}</td>"
                    f"<td>{html.escape(dev['role'])}</td>"
                    f"<td>{html.escape(dev['mgmt_ip'])}</td>"
                    f"<td><a href='/config?file={cfg}'>{cfg}</a></td>"
                    f"</tr>"
                )
            page = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>NetOps Config Viewer (Local Lab)</title>
<style>
  body {{ font-family: system-ui, sans-serif; background: #f8f9fa; color: #202124; margin: 2rem; }}
  .card {{ background: #ffffff; border: 1px solid #dadce0; border-radius: 8px; padding: 1.5rem; max-width: 820px; }}
  .badge {{ display: inline-block; padding: 0.25rem 0.6rem; border-radius: 4px; font-weight: 600; background: {badge_bg}; color: {badge_fg}; }}
  table {{ width: 100%; border-collapse: collapse; margin-top: 1rem; }}
  th, td {{ text-align: left; padding: 0.5rem 0.75rem; border-bottom: 1px solid #e0e0e0; }}
  th {{ background: #f1f3f4; }}
  code {{ background: #f1f3f4; padding: 0.1rem 0.35rem; border-radius: 3px; }}
</style>
</head>
<body>
<div class="card">
  <h1>NetOps Config Viewer</h1>
  <p>Local Lab Target Only (127.0.0.1) &mdash; Mode: <span class="badge">{mode_label}</span></p>
  <p>Endpoints: <code>GET /devices</code>, <code>GET /config?file=&lt;name&gt;</code>, <code>GET /health</code></p>
  <table>
    <thead><tr><th>Device</th><th>Hostname</th><th>Role</th><th>Mgmt Address</th><th>Config</th></tr></thead>
    <tbody>{''.join(rows)}</tbody>
  </table>
</div>
</body>
</html>"""
            self._send(200, page.encode("utf-8"), "text/html; charset=utf-8")
            return

        if route == "/config":
            params = parse_qs(parsed.query)
            filename = params.get("file", [""])[0]
            if not filename:
                body = json.dumps({"error": "missing file parameter"}).encode("utf-8")
                self._send(400, body, "application/json; charset=utf-8", "missing_param")
                return

            if SAFE_CONFIG_MODE:
                allowed = allowed_config_files()
                base_resolved = CONFIG_DIR.resolve()
                candidate = (CONFIG_DIR / filename).resolve()
                if filename not in allowed or not candidate.is_relative_to(base_resolved):
                    body = json.dumps(
                        {
                            "error": "forbidden",
                            "detail": "Blocked: filename must be in device allowlist and inside configs directory.",
                        }
                    ).encode("utf-8")
                    self._send(
                        403,
                        body,
                        "application/json; charset=utf-8",
                        f"blocked_traversal file={filename}",
                    )
                    return
                target = candidate
            else:
                # Deliberately vulnerable: unsafely joins CONFIG_DIR with user-supplied file parameter
                target = Path(os.path.join(str(CONFIG_DIR), filename))

            if not target.is_file():
                body = json.dumps({"error": "not found"}).encode("utf-8")
                self._send(404, body, "application/json; charset=utf-8", f"not_found file={filename}")
                return

            content = target.read_bytes()
            self._send(
                200,
                content,
                "text/plain; charset=utf-8",
                f"served={target.resolve()}",
            )
            return

        body = json.dumps({"error": "not found"}).encode("utf-8")
        self._send(404, body, "application/json; charset=utf-8")


if __name__ == "__main__":
    server = ThreadingHTTPServer(("0.0.0.0", PORT), NetOpsHandler)
    log_access("START", "/", 200, f"listening_port={PORT}")
    server.serve_forever()
