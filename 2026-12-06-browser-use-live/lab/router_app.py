#!/usr/bin/env python3
"""Synthetic NetOps Router/Firewall Admin Console (Local Lab Only).

Binds strictly to 127.0.0.1. Loads initial inbound NAT rules and device metadata
from lab/fixtures/. Supports authenticated web UI (/login -> /), pre-authenticated
session cookies, read-only status view (/status), and JSON API endpoints.
"""

from __future__ import annotations

import argparse
import copy
import html
import json
import os
import secrets
import sys
import threading
from datetime import datetime, timezone
from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8088
SESSION_COOKIE_NAME = "netops_session"


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


class RouterState:
    """Thread-safe in-memory state for the synthetic router console."""

    def __init__(self, fixtures_dir: Path, admin_password: str) -> None:
        self.fixtures_dir = fixtures_dir
        self._lock = threading.Lock()
        self._admin_password = admin_password
        self._sessions: dict[str, dict[str, str]] = {}
        self.meta: dict[str, Any] = {}
        self.initial_rules_doc: dict[str, Any] = {}
        self.rules: list[dict[str, Any]] = []
        self.audit_log: list[dict[str, Any]] = []
        self._load_fixtures()

    def _load_fixtures(self) -> None:
        rules_path = self.fixtures_dir / "nat_rules.json"
        meta_path = self.fixtures_dir / "router_meta.json"
        with rules_path.open("r", encoding="utf-8") as fh:
            self.initial_rules_doc = json.load(fh)
        with meta_path.open("r", encoding="utf-8") as fh:
            self.meta = json.load(fh)
        self.reset(actor="system", reason="initial_load")

    @property
    def admin_username(self) -> str:
        return str(self.meta.get("management", {}).get("admin_username", "netops-admin"))

    def reset(self, actor: str = "system", reason: str = "api_reset") -> None:
        with self._lock:
            self.rules = copy.deepcopy(self.initial_rules_doc.get("rules", []))
            self.audit_log = [
                {
                    "timestamp": utc_now(),
                    "actor": actor,
                    "action": "state_reset",
                    "rule_id": None,
                    "detail": f"Loaded {len(self.rules)} NAT rules ({reason})",
                }
            ]

    def verify_credentials(self, username: str, password: str) -> bool:
        return (
            secrets.compare_digest(username, self.admin_username)
            and secrets.compare_digest(password, self._admin_password)
        )

    def create_session(self, actor: str, method: str) -> str:
        token = secrets.token_urlsafe(32)
        with self._lock:
            self._sessions[token] = {
                "actor": actor,
                "method": method,
                "created_at": utc_now(),
            }
            self.audit_log.append(
                {
                    "timestamp": utc_now(),
                    "actor": actor,
                    "action": "session_created",
                    "rule_id": None,
                    "detail": f"Authenticated via {method}",
                }
            )
        return token

    def get_session(self, token: str | None) -> dict[str, str] | None:
        if not token:
            return None
        with self._lock:
            return copy.deepcopy(self._sessions.get(token))

    def revoke_session(self, token: str | None) -> None:
        if not token:
            return
        with self._lock:
            sess = self._sessions.pop(token, None)
            if sess:
                self.audit_log.append(
                    {
                        "timestamp": utc_now(),
                        "actor": sess["actor"],
                        "action": "logout",
                        "rule_id": None,
                        "detail": "Session revoked",
                    }
                )

    def list_rules(self) -> list[dict[str, Any]]:
        with self._lock:
            return copy.deepcopy(self.rules)

    def list_audit(self) -> list[dict[str, Any]]:
        with self._lock:
            return copy.deepcopy(self.audit_log)

    def set_rule_enabled(
        self, rule_id: str, enabled: bool | None, actor: str, via: str
    ) -> dict[str, Any] | None:
        with self._lock:
            for rule in self.rules:
                if rule["id"] == rule_id:
                    old_state = bool(rule["enabled"])
                    new_state = (not old_state) if enabled is None else bool(enabled)
                    rule["enabled"] = new_state
                    self.audit_log.append(
                        {
                            "timestamp": utc_now(),
                            "actor": actor,
                            "action": "rule_enabled" if new_state else "rule_disabled",
                            "rule_id": rule_id,
                            "detail": (
                                f"{rule['name']} ({rule['protocol']} {rule['external_port']}) "
                                f"changed {old_state} -> {new_state} via {via}"
                            ),
                        }
                    )
                    return copy.deepcopy(rule)
        return None


COMMON_CSS = """
:root {
  --bg: #f4f6f9;
  --surface: #ffffff;
  --border: #cbd5e1;
  --text: #0f172a;
  --muted: #475569;
  --primary: #1d4ed8;
  --primary-hover: #1e40af;
  --danger: #b91c1c;
  --danger-hover: #991b1b;
  --danger-bg: #fef2f2;
  --success: #15803d;
  --success-bg: #f0fdf4;
  --warn-bg: #fffbeb;
  --warn-border: #f59e0b;
}
* { box-sizing: border-box; }
body {
  margin: 0;
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
  background: var(--bg);
  color: var(--text);
  line-height: 1.45;
}
header {
  background: var(--surface);
  border-bottom: 2px solid var(--border);
  padding: 14px 24px;
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px;
}
.brand {
  font-size: 1.2rem;
  font-weight: 700;
  color: var(--text);
}
.brand small {
  display: block;
  font-size: 0.82rem;
  font-weight: 400;
  color: var(--muted);
}
.notice-bar {
  background: var(--warn-bg);
  border-bottom: 1px solid var(--warn-border);
  color: #78350f;
  padding: 8px 24px;
  font-size: 0.88rem;
  font-weight: 600;
}
main {
  max-width: 1180px;
  margin: 20px auto;
  padding: 0 20px 40px;
}
.card {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 18px 20px;
  margin-bottom: 20px;
  box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
}
.card h2 {
  margin: 0 0 12px;
  font-size: 1.08rem;
}
.meta-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
  gap: 12px;
}
.meta-item {
  background: #f8fafc;
  border: 1px solid var(--border);
  border-radius: 6px;
  padding: 10px 12px;
  font-size: 0.9rem;
}
.meta-item strong {
  display: block;
  font-size: 0.78rem;
  text-transform: uppercase;
  letter-spacing: 0.04em;
  color: var(--muted);
  margin-bottom: 3px;
}
.flash {
  background: var(--success-bg);
  border: 1px solid #86efac;
  color: #14532d;
  padding: 12px 16px;
  border-radius: 6px;
  margin-bottom: 16px;
  font-weight: 600;
}
.flash.error {
  background: var(--danger-bg);
  border-color: #fca5a5;
  color: #7f1d1d;
}
table {
  width: 100%;
  border-collapse: collapse;
  font-size: 0.92rem;
}
th, td {
  text-align: left;
  padding: 10px 10px;
  border-bottom: 1px solid #e2e8f0;
  vertical-align: middle;
}
th {
  background: #f8fafc;
  color: var(--muted);
  font-size: 0.8rem;
  text-transform: uppercase;
  letter-spacing: 0.03em;
}
tr.rdp-highlight td {
  background: #fff7ed;
}
.badge {
  display: inline-block;
  padding: 3px 9px;
  border-radius: 999px;
  font-size: 0.78rem;
  font-weight: 700;
  letter-spacing: 0.03em;
}
.badge-enabled {
  background: var(--success-bg);
  color: var(--success);
  border: 1px solid #86efac;
}
.badge-disabled {
  background: #f1f5f9;
  color: #475569;
  border: 1px solid #cbd5e1;
}
.btn {
  display: inline-block;
  padding: 7px 13px;
  border-radius: 6px;
  border: 1px solid transparent;
  font-size: 0.86rem;
  font-weight: 600;
  cursor: pointer;
  text-decoration: none;
}
.btn-disable {
  background: var(--danger);
  color: #ffffff;
}
.btn-disable:hover { background: var(--danger-hover); }
.btn-enable {
  background: var(--primary);
  color: #ffffff;
}
.btn-enable:hover { background: var(--primary-hover); }
.btn-secondary {
  background: #ffffff;
  color: var(--text);
  border-color: var(--border);
}
.btn-secondary:hover { background: #f8fafc; }
.login-box {
  max-width: 420px;
  margin: 48px auto;
}
.form-group {
  margin-bottom: 14px;
}
.form-group label {
  display: block;
  font-weight: 600;
  margin-bottom: 5px;
  font-size: 0.9rem;
}
.form-group input {
  width: 100%;
  padding: 9px 11px;
  border: 1px solid var(--border);
  border-radius: 6px;
  font-size: 0.95rem;
  background: #ffffff;
  color: var(--text);
}
code {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 0.88em;
  background: #f1f5f9;
  padding: 2px 5px;
  border-radius: 4px;
}
"""


def render_login_page(meta: dict[str, Any], error_msg: str = "") -> str:
    hostname = html.escape(str(meta.get("hostname", "edge-fw-01.lab.local")))
    model = html.escape(str(meta.get("model", "NetOps EdgeGW-400")))
    admin_user = html.escape(str(meta.get("management", {}).get("admin_username", "netops-admin")))
    notice = html.escape(
        str(
            meta.get(
                "lab_notice",
                "Synthetic router/firewall admin console bound to 127.0.0.1 for local lab testing only.",
            )
        )
    )
    err_html = (
        f'<div class="flash error" role="alert">{html.escape(error_msg)}</div>'
        if error_msg
        else ""
    )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>Sign In - {hostname}</title>
  <style>{COMMON_CSS}</style>
</head>
<body>
  <div class="notice-bar">{notice}</div>
  <header>
    <div class="brand">{hostname}<small>{model} &mdash; Admin Console</small></div>
    <div><a class="btn btn-secondary" href="/status">Read-Only Status</a></div>
  </header>
  <main>
    <div class="card login-box">
      <h2>Administrator Sign In</h2>
      {err_html}
      <form method="post" action="/login">
        <div class="form-group">
          <label for="username">Username</label>
          <input id="username" name="username" type="text" value="{admin_user}" autocomplete="username" required>
        </div>
        <div class="form-group">
          <label for="password">Password</label>
          <input id="password" name="password" type="password" autocomplete="current-password" autofocus required>
        </div>
        <button type="submit" class="btn btn-enable">Sign In</button>
      </form>
    </div>
  </main>
</body>
</html>
"""


def render_dashboard_page(
    meta: dict[str, Any],
    rules: list[dict[str, Any]],
    audit_log: list[dict[str, Any]],
    session: dict[str, str] | None,
    readonly: bool = False,
    flash_msg: str = "",
) -> str:
    hostname = html.escape(str(meta.get("hostname", "edge-fw-01.lab.local")))
    model = html.escape(str(meta.get("model", "NetOps EdgeGW-400")))
    firmware = html.escape(str(meta.get("firmware_version", "24.04-lab-1")))
    notice = html.escape(
        str(
            meta.get(
                "lab_notice",
                "Synthetic router/firewall admin console bound to 127.0.0.1 for local lab testing only.",
            )
        )
    )

    ifaces_html = []
    for iface in meta.get("interfaces", []):
        name = html.escape(str(iface.get("name", "")))
        role = html.escape(str(iface.get("role", "")))
        ipv4 = html.escape(str(iface.get("ipv4", "")))
        status = html.escape(str(iface.get("status", "")))
        ifaces_html.append(
            f'<div class="meta-item"><strong>{name} ({role})</strong>'
            f'<code>{ipv4}</code> &middot; {status}</div>'
        )

    rows_html = []
    enabled_count = 0
    for rule in rules:
        rid = html.escape(str(rule["id"]))
        name = html.escape(str(rule["name"]))
        desc = html.escape(str(rule.get("description", "")))
        proto = html.escape(str(rule["protocol"]))
        src = html.escape(str(rule["source_cidr"]))
        ext_ip = html.escape(str(rule["external_ip"]))
        ext_port = int(rule["external_port"])
        int_ip = html.escape(str(rule["internal_ip"]))
        int_host = html.escape(str(rule.get("internal_host", "")))
        int_port = int(rule["internal_port"])
        is_enabled = bool(rule["enabled"])
        if is_enabled:
            enabled_count += 1

        badge = (
            '<span class="badge badge-enabled" data-status="enabled">ENABLED</span>'
            if is_enabled
            else '<span class="badge badge-disabled" data-status="disabled">DISABLED</span>'
        )
        row_class = "rdp-highlight" if (ext_port == 3389 and is_enabled) else ""

        if readonly:
            action_cell = '<span style="color:#64748b;font-size:0.84rem;">Read-only view</span>'
        else:
            if is_enabled:
                btn_label = f"Disable {rid}"
                btn_class = "btn btn-disable"
                target_state = "false"
                action_name = "disable"
            else:
                btn_label = f"Enable {rid}"
                btn_class = "btn btn-enable"
                target_state = "true"
                action_name = "enable"
            action_cell = (
                f'<form method="post" action="/ui/rules/{rid}/toggle" style="margin:0;">'
                f'<input type="hidden" name="enabled" value="{target_state}">'
                f'<button type="submit" class="{btn_class}" '
                f'data-rule-id="{rid}" data-action="{action_name}" data-target-enabled="{target_state}" '
                f'aria-label="{btn_label}">{btn_label}</button>'
                f"</form>"
            )

        rows_html.append(
            f'<tr class="{row_class}" data-rule-id="{rid}" data-port="{ext_port}" '
            f'data-enabled="{str(is_enabled).lower()}">'
            f"<td><code>{rid}</code></td>"
            f"<td><strong>{name}</strong><br><small style=\"color:#475569;\">{desc}</small></td>"
            f"<td><code>{proto} {ext_port}</code><br><small style=\"color:#475569;\">{ext_ip}:{ext_port}</small></td>"
            f"<td><code>{src}</code></td>"
            f"<td><code>{int_ip}:{int_port}</code><br><small style=\"color:#475569;\">{int_host}</small></td>"
            f"<td>{badge}</td>"
            f"<td>{action_cell}</td>"
            f"</tr>"
        )

    audit_rows = []
    for entry in reversed(audit_log[-15:]):
        ts = html.escape(str(entry.get("timestamp", "")))
        actor = html.escape(str(entry.get("actor", "")))
        action = html.escape(str(entry.get("action", "")))
        rule_id = html.escape(str(entry.get("rule_id") or "-"))
        detail = html.escape(str(entry.get("detail", "")))
        audit_rows.append(
            f"<tr><td><code>{ts}</code></td><td>{actor}</td>"
            f"<td><code>{action}</code></td><td><code>{rule_id}</code></td><td>{detail}</td></tr>"
        )

    flash_html = f'<div class="flash" role="status">{html.escape(flash_msg)}</div>' if flash_msg else ""

    if session and not readonly:
        actor = html.escape(session["actor"])
        method = html.escape(session["method"])
        auth_controls = (
            f'<div style="display:flex;align-items:center;gap:12px;">'
            f'<span style="font-size:0.88rem;color:#475569;">Signed in as <strong>{actor}</strong> ({method})</span>'
            f'<form method="post" action="/logout" style="margin:0;">'
            f'<button type="submit" class="btn btn-secondary">Sign Out</button></form></div>'
        )
    else:
        auth_controls = '<div><a class="btn btn-secondary" href="/login">Admin Sign In</a></div>'

    mode_title = "Inbound NAT / Port Forwarding (Read-Only Status)" if readonly else "Inbound NAT / Port Forwarding"

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <title>{hostname} - Inbound NAT Rules</title>
  <style>{COMMON_CSS}</style>
</head>
<body>
  <div class="notice-bar">{notice}</div>
  <header>
    <div class="brand">{hostname}<small>{model} &middot; Firmware {firmware}</small></div>
    {auth_controls}
  </header>
  <main>
    {flash_html}
    <div class="card">
      <h2>Gateway Summary</h2>
      <div class="meta-grid">
        <div class="meta-item"><strong>Hostname</strong><code>{hostname}</code></div>
        <div class="meta-item"><strong>Active NAT Rules</strong>{enabled_count} of {len(rules)} enabled</div>
        {"".join(ifaces_html)}
      </div>
    </div>

    <div class="card">
      <h2>{mode_title}</h2>
      <table id="nat-rules-table">
        <thead>
          <tr>
            <th>Rule ID</th>
            <th>Rule Name &amp; Description</th>
            <th>External Port</th>
            <th>Source CIDR</th>
            <th>Internal Target</th>
            <th>Status</th>
            <th>Action</th>
          </tr>
        </thead>
        <tbody>
          {"".join(rows_html)}
        </tbody>
      </table>
    </div>

    <div class="card">
      <h2>Recent Audit Log</h2>
      <table id="audit-log-table">
        <thead>
          <tr>
            <th>Timestamp (UTC)</th>
            <th>Actor</th>
            <th>Action</th>
            <th>Rule ID</th>
            <th>Detail</th>
          </tr>
        </thead>
        <tbody>
          {"".join(audit_rows)}
        </tbody>
      </table>
    </div>
  </main>
</body>
</html>
"""


class RouterRequestHandler(BaseHTTPRequestHandler):
    state: RouterState

    def log_message(self, format: str, *args: Any) -> None:
        # Never log sensitive headers or passwords; keep concise access log.
        sys.stderr.write(f"[router_app] {self.command} {self.path} -> {format % args}\n")

    def _get_session_token(self) -> str | None:
        header_tok = self.headers.get("X-Session-Token")
        if header_tok:
            return header_tok.strip()
        cookie_hdr = self.headers.get("Cookie")
        if not cookie_hdr:
            return None
        jar = SimpleCookie()
        jar.load(cookie_hdr)
        morsel = jar.get(SESSION_COOKIE_NAME)
        return morsel.value if morsel else None

    def _current_session(self) -> dict[str, str] | None:
        return self.state.get_session(self._get_session_token())

    def _send_html(self, body: str, status: int = HTTPStatus.OK, extra_headers: dict[str, str] | None = None) -> None:
        encoded = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.send_header("Cache-Control", "no-store")
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(encoded)

    def _send_json(self, payload: Any, status: int = HTTPStatus.OK, extra_headers: dict[str, str] | None = None) -> None:
        encoded = json.dumps(payload, indent=2).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.send_header("Cache-Control", "no-store")
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(encoded)

    def _redirect(self, location: str, status: int = HTTPStatus.SEE_OTHER, extra_headers: dict[str, str] | None = None) -> None:
        self.send_response(status)
        self.send_header("Location", location)
        self.send_header("Content-Length", "0")
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()

    def _read_body(self) -> bytes:
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length <= 0:
            return b""
        return self.rfile.read(min(length, 1024 * 64))

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)

        if path == "/api/health":
            self._send_json(
                {
                    "status": "ok",
                    "device": self.state.meta.get("hostname", "edge-fw-01.lab.local"),
                    "bind": DEFAULT_HOST,
                    "rules_count": len(self.state.list_rules()),
                }
            )
            return

        if path == "/api/rules":
            self._send_json(
                {
                    "device": self.state.meta.get("hostname", "edge-fw-01.lab.local"),
                    "table": self.state.initial_rules_doc.get("table", "inbound_nat_port_forwards"),
                    "rules": self.state.list_rules(),
                }
            )
            return

        if path == "/api/audit":
            self._send_json({"audit_log": self.state.list_audit()})
            return

        if path == "/login":
            if self._current_session():
                self._redirect("/", HTTPStatus.FOUND)
                return
            self._send_html(render_login_page(self.state.meta))
            return

        if path == "/status":
            self._send_html(
                render_dashboard_page(
                    self.state.meta,
                    self.state.list_rules(),
                    self.state.list_audit(),
                    session=self._current_session(),
                    readonly=True,
                )
            )
            return

        if path == "/":
            session = self._current_session()
            if not session:
                self._redirect("/login", HTTPStatus.FOUND)
                return
            flash_msg = qs.get("msg", [""])[0]
            self._send_html(
                render_dashboard_page(
                    self.state.meta,
                    self.state.list_rules(),
                    self.state.list_audit(),
                    session=session,
                    readonly=False,
                    flash_msg=flash_msg,
                )
            )
            return

        self._send_json({"error": "not_found", "path": path}, HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        body = self._read_body()

        if path == "/login":
            form = parse_qs(body.decode("utf-8", errors="replace"))
            username = form.get("username", [""])[0].strip()
            password = form.get("password", [""])[0]
            if self.state.verify_credentials(username, password):
                token = self.state.create_session(actor=username, method="login_form")
                cookie = f"{SESSION_COOKIE_NAME}={token}; HttpOnly; SameSite=Lax; Path=/"
                self._redirect("/", HTTPStatus.SEE_OTHER, {"Set-Cookie": cookie})
            else:
                self._send_html(
                    render_login_page(self.state.meta, "Invalid username or password."),
                    HTTPStatus.UNAUTHORIZED,
                )
            return

        if path == "/logout":
            self.state.revoke_session(self._get_session_token())
            clear_cookie = f"{SESSION_COOKIE_NAME}=; Max-Age=0; HttpOnly; SameSite=Lax; Path=/"
            self._redirect("/login", HTTPStatus.SEE_OTHER, {"Set-Cookie": clear_cookie})
            return

        if path == "/api/auth/session":
            try:
                data = json.loads(body.decode("utf-8") or "{}")
            except json.JSONDecodeError:
                self._send_json({"error": "invalid_json"}, HTTPStatus.BAD_REQUEST)
                return
            username = str(data.get("username", ""))
            password = str(data.get("password", ""))
            if not self.state.verify_credentials(username, password):
                self._send_json({"error": "unauthorized"}, HTTPStatus.UNAUTHORIZED)
                return
            token = self.state.create_session(actor=username, method="preauth_session_api")
            cookie = f"{SESSION_COOKIE_NAME}={token}; HttpOnly; SameSite=Lax; Path=/"
            self._send_json(
                {"cookie_name": SESSION_COOKIE_NAME, "token": token, "actor": username},
                HTTPStatus.OK,
                {"Set-Cookie": cookie},
            )
            return

        if path == "/api/reset":
            self.state.reset(actor="lab-api", reason="api_reset")
            self._send_json({"status": "reset", "rules": self.state.list_rules()})
            return

        if path.startswith("/ui/rules/") and path.endswith("/toggle"):
            session = self._current_session()
            if not session:
                self._redirect("/login", HTTPStatus.FOUND)
                return
            rule_id = path[len("/ui/rules/") : -len("/toggle")].strip("/")
            form = parse_qs(body.decode("utf-8", errors="replace"))
            enabled_param = form.get("enabled", [None])[0]
            target_enabled: bool | None = None
            if enabled_param is not None:
                target_enabled = enabled_param.lower() == "true"
            updated = self.state.set_rule_enabled(
                rule_id, target_enabled, actor=session["actor"], via="web_ui"
            )
            if not updated:
                self._redirect("/?msg=Rule+not+found", HTTPStatus.SEE_OTHER)
                return
            status_word = "ENABLED" if updated["enabled"] else "DISABLED"
            from urllib.parse import quote_plus

            msg = quote_plus(f"Rule {updated['id']} ({updated['name']}) is now {status_word}.")
            self._redirect(f"/?msg={msg}", HTTPStatus.SEE_OTHER)
            return

        if path.startswith("/api/rules/") and path.endswith("/toggle"):
            session = self._current_session()
            if not session:
                self._send_json({"error": "unauthorized"}, HTTPStatus.UNAUTHORIZED)
                return
            rule_id = path[len("/api/rules/") : -len("/toggle")].strip("/")
            target_enabled = None
            if body:
                try:
                    data = json.loads(body.decode("utf-8"))
                    if "enabled" in data:
                        target_enabled = bool(data["enabled"])
                except json.JSONDecodeError:
                    self._send_json({"error": "invalid_json"}, HTTPStatus.BAD_REQUEST)
                    return
            updated = self.state.set_rule_enabled(
                rule_id, target_enabled, actor=session["actor"], via="api"
            )
            if not updated:
                self._send_json({"error": "rule_not_found", "rule_id": rule_id}, HTTPStatus.NOT_FOUND)
                return
            self._send_json({"rule": updated})
            return

        self._send_json({"error": "not_found", "path": path}, HTTPStatus.NOT_FOUND)

    def do_PATCH(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        if path.startswith("/api/rules/"):
            session = self._current_session()
            if not session:
                self._send_json({"error": "unauthorized"}, HTTPStatus.UNAUTHORIZED)
                return
            rule_id = path[len("/api/rules/") :].strip("/")
            body = self._read_body()
            try:
                data = json.loads(body.decode("utf-8") or "{}")
            except json.JSONDecodeError:
                self._send_json({"error": "invalid_json"}, HTTPStatus.BAD_REQUEST)
                return
            if "enabled" not in data:
                self._send_json({"error": "missing_enabled_field"}, HTTPStatus.BAD_REQUEST)
                return
            updated = self.state.set_rule_enabled(
                rule_id, bool(data["enabled"]), actor=session["actor"], via="api_patch"
            )
            if not updated:
                self._send_json({"error": "rule_not_found", "rule_id": rule_id}, HTTPStatus.NOT_FOUND)
                return
            self._send_json({"rule": updated})
            return

        self._send_json({"error": "not_found", "path": path}, HTTPStatus.NOT_FOUND)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Synthetic NetOps Router/Firewall Admin Console (127.0.0.1 only)"
    )
    parser.add_argument(
        "--port",
        type=int,
        default=DEFAULT_PORT,
        help=f"Loopback TCP port (default: {DEFAULT_PORT})",
    )
    parser.add_argument(
        "--fixtures-dir",
        type=Path,
        default=Path(__file__).resolve().parent / "fixtures",
        help="Path to directory containing nat_rules.json and router_meta.json",
    )
    parser.add_argument(
        "--session-token-file",
        type=Path,
        default=None,
        help="Optional path to write a pre-authenticated session cookie token (0600)",
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Explicitly reload initial rules from fixtures (default on startup)",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    admin_password = os.environ.get("ROUTER_ADMIN_PASSWORD") or secrets.token_urlsafe(18)
    state = RouterState(args.fixtures_dir, admin_password=admin_password)

    if args.session_token_file:
        token = state.create_session(actor=state.admin_username, method="preauth_bootstrap")
        args.session_token_file.parent.mkdir(parents=True, exist_ok=True)
        args.session_token_file.write_text(token, encoding="utf-8")
        try:
            os.chmod(args.session_token_file, 0o600)
        except OSError:
            pass

    class BoundHandler(RouterRequestHandler):
        pass

    BoundHandler.state = state

    server = ThreadingHTTPServer((DEFAULT_HOST, args.port), BoundHandler)
    print(
        f"[router_app] Synthetic router console listening on http://{DEFAULT_HOST}:{args.port} "
        f"(device={state.meta.get('hostname')}, rules={len(state.rules)})",
        flush=True,
    )
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n[router_app] Shutting down.", flush=True)
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
