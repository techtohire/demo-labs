#!/usr/bin/env python3
"""Synthetic NetOps Firewall Admin Web GUI (127.0.0.1 lab target only).

Serves a light-theme firewall administration interface backed by JSON fixtures
under lab/fixtures/. Binds strictly to 127.0.0.1.
"""

from __future__ import annotations

import argparse
import html
import json
import os
import secrets
import sys
from http import HTTPStatus
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

BIND_HOST = "127.0.0.1"
DEFAULT_PORT = 18080
FIXTURES_DIR = Path(__file__).resolve().parent / "fixtures"

CSS = """
:root {
  --bg: #f6f8fa;
  --surface: #ffffff;
  --border: #d0d7de;
  --text: #1f2328;
  --muted: #59636e;
  --accent: #0969da;
  --accent-hover: #0550ae;
  --banner-bg: #fff8c5;
  --banner-border: #d4a72c;
  --banner-text: #4d2d00;
  --allow-bg: #dafbe1;
  --allow-text: #116329;
  --deny-bg: #ffebe9;
  --deny-text: #cf222e;
  --tag-bg: #ddf4ff;
  --tag-text: #0969da;
}
* { box-sizing: border-box; }
body {
  margin: 0;
  font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
  background: var(--bg);
  color: var(--text);
  line-height: 1.5;
}
.lab-banner {
  background: var(--banner-bg);
  border-bottom: 1px solid var(--banner-border);
  color: var(--banner-text);
  font-size: 13px;
  font-weight: 600;
  padding: 8px 24px;
  text-align: center;
}
header {
  background: var(--surface);
  border-bottom: 1px solid var(--border);
  padding: 14px 24px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
}
.brand {
  display: flex;
  flex-direction: column;
}
.brand-title {
  font-size: 18px;
  font-weight: 700;
  color: var(--text);
}
.brand-sub {
  font-size: 12px;
  color: var(--muted);
}
nav {
  display: flex;
  align-items: center;
  gap: 10px;
}
nav a {
  text-decoration: none;
  color: var(--text);
  font-size: 14px;
  font-weight: 600;
  padding: 7px 14px;
  border-radius: 6px;
  border: 1px solid transparent;
}
nav a:hover {
  background: var(--bg);
  border-color: var(--border);
}
nav a.active {
  background: var(--accent);
  color: #ffffff;
}
main {
  max-width: 1200px;
  margin: 28px auto;
  padding: 0 24px;
}
.card {
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 8px;
  padding: 20px 24px;
  box-shadow: 0 1px 2px rgba(31, 35, 40, 0.04);
}
.login-card {
  max-width: 420px;
  margin: 48px auto;
}
h1 {
  margin: 0 0 6px 0;
  font-size: 20px;
}
.subtitle {
  margin: 0 0 18px 0;
  font-size: 14px;
  color: var(--muted);
}
.form-group {
  margin-bottom: 16px;
}
label {
  display: block;
  font-size: 13px;
  font-weight: 600;
  margin-bottom: 6px;
}
input[type="text"], input[type="password"] {
  width: 100%;
  padding: 9px 12px;
  font-size: 14px;
  border: 1px solid var(--border);
  border-radius: 6px;
  background: #ffffff;
  color: var(--text);
}
input:focus {
  outline: 2px solid var(--accent);
  outline-offset: -1px;
}
button[type="submit"] {
  width: 100%;
  padding: 10px 16px;
  font-size: 14px;
  font-weight: 600;
  color: #ffffff;
  background: var(--accent);
  border: none;
  border-radius: 6px;
  cursor: pointer;
}
button[type="submit"]:hover {
  background: var(--accent-hover);
}
.error {
  background: var(--deny-bg);
  color: var(--deny-text);
  border: 1px solid #ff8182;
  border-radius: 6px;
  padding: 10px 12px;
  font-size: 13px;
  margin-bottom: 16px;
}
.table-wrap {
  overflow-x: auto;
}
table {
  width: 100%;
  border-collapse: collapse;
  font-size: 13px;
}
th, td {
  text-align: left;
  padding: 10px 12px;
  border-bottom: 1px solid var(--border);
  white-space: nowrap;
}
th {
  background: #f6f8fa;
  font-weight: 700;
  color: var(--muted);
  font-size: 12px;
}
td.desc {
  white-space: normal;
  min-width: 220px;
}
.badge {
  display: inline-block;
  padding: 2px 8px;
  border-radius: 12px;
  font-size: 12px;
  font-weight: 600;
}
.badge-allow { background: var(--allow-bg); color: var(--allow-text); }
.badge-deny { background: var(--deny-bg); color: var(--deny-text); }
.badge-nat { background: var(--tag-bg); color: var(--tag-text); }
code {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 12px;
}
"""


def load_fixtures(fixtures_dir: Path) -> tuple[dict, list[dict], list[dict]]:
    auth_cfg = json.loads((fixtures_dir / "auth.json").read_text(encoding="utf-8"))
    nat_rules = json.loads((fixtures_dir / "nat_rules.json").read_text(encoding="utf-8"))
    fw_rules = json.loads((fixtures_dir / "firewall_rules.json").read_text(encoding="utf-8"))
    return auth_cfg, nat_rules, fw_rules


def render_page(title: str, appliance: dict, body_html: str, active_nav: str = "", authed: bool = False) -> str:
    hostname = html.escape(appliance["hostname"])
    model = html.escape(appliance["model"])
    site = html.escape(appliance["site"])
    nav_html = ""
    if authed:
        nat_cls = "active" if active_nav == "nat" else ""
        fw_cls = "active" if active_nav == "firewall" else ""
        nav_html = (
            f'<nav aria-label="Primary">'
            f'<a id="nav-nat" class="{nat_cls}" href="/nat">NAT Rules</a>'
            f'<a id="nav-firewall" class="{fw_cls}" href="/firewall">Firewall Rules</a>'
            f'<a id="nav-logout" href="/logout">Sign Out</a>'
            f"</nav>"
        )
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{html.escape(title)} - {hostname}</title>
  <style>{CSS}</style>
</head>
<body>
  <div class="lab-banner" role="banner">
    Synthetic Lab Target Only (127.0.0.1) &mdash; {model} &middot; {hostname} ({site})
  </div>
  <header>
    <div class="brand">
      <span class="brand-title">{model} Admin Console</span>
      <span class="brand-sub">Appliance: {hostname} &middot; Site: {site}</span>
    </div>
    {nav_html}
  </header>
  <main>
    {body_html}
  </main>
</body>
</html>
"""


def render_login(appliance: dict, error_msg: str = "") -> str:
    err_html = f'<div class="error" role="alert">{html.escape(error_msg)}</div>' if error_msg else ""
    body = f"""
    <section class="card login-card">
      <h1>Firewall Administrator Sign In</h1>
      <p class="subtitle">Local synthetic lab appliance. Authenticate to view NAT and firewall policy tables.</p>
      {err_html}
      <form id="login-form" method="post" action="/login">
        <div class="form-group">
          <label for="username">Username</label>
          <input id="username" name="username" type="text" autocomplete="username" required>
        </div>
        <div class="form-group">
          <label for="password">Password</label>
          <input id="password" name="password" type="password" autocomplete="current-password" required>
        </div>
        <button id="login-submit" type="submit">Sign In</button>
      </form>
    </section>
    """
    return render_page("Sign In", appliance, body, authed=False)


def render_nat(appliance: dict, nat_rules: list[dict]) -> str:
    rows = []
    for r in nat_rules:
        rows.append(
            "<tr>"
            f"<td><code>{html.escape(str(r['id']))}</code></td>"
            f'<td><span class="badge badge-nat">{html.escape(str(r["type"]))}</span></td>'
            f"<td><code>{html.escape(str(r['src_cidr']))}</code></td>"
            f"<td><code>{html.escape(str(r['dst_ip']))}</code></td>"
            f"<td><code>{html.escape(str(r['translated_ip']))}</code></td>"
            f"<td>{html.escape(str(r['protocol']))}</td>"
            f"<td>{html.escape(str(r['port']))}</td>"
            f'<td class="desc">{html.escape(str(r["comment"]))}</td>'
            "</tr>"
        )
    body = f"""
    <section class="card">
      <h1>NAT Rules</h1>
      <p class="subtitle">Active address translation policy ({len(nat_rules)} rules loaded from synthetic fixture).</p>
      <div class="table-wrap">
        <table id="nat-rules-table">
          <thead>
            <tr>
              <th>id</th>
              <th>type</th>
              <th>src_cidr</th>
              <th>dst_ip</th>
              <th>translated_ip</th>
              <th>protocol</th>
              <th>port</th>
              <th>comment</th>
            </tr>
          </thead>
          <tbody>
            {"".join(rows)}
          </tbody>
        </table>
      </div>
    </section>
    """
    return render_page("NAT Rules", appliance, body, active_nav="nat", authed=True)


def render_firewall(appliance: dict, fw_rules: list[dict]) -> str:
    rows = []
    for r in fw_rules:
        action_val = str(r["action"])
        badge_cls = "badge-allow" if action_val.lower() == "allow" else "badge-deny"
        rows.append(
            "<tr>"
            f"<td><code>{html.escape(str(r['id']))}</code></td>"
            f"<td>{html.escape(str(r['zone_src']))}</td>"
            f"<td>{html.escape(str(r['zone_dst']))}</td>"
            f"<td><code>{html.escape(str(r['src_cidr']))}</code></td>"
            f"<td><code>{html.escape(str(r['dst_cidr']))}</code></td>"
            f"<td>{html.escape(str(r['protocol']))}</td>"
            f"<td>{html.escape(str(r['port']))}</td>"
            f'<td><span class="badge {badge_cls}">{html.escape(action_val)}</span></td>'
            f'<td class="desc">{html.escape(str(r["description"]))}</td>'
            "</tr>"
        )
    body = f"""
    <section class="card">
      <h1>Firewall Rules</h1>
      <p class="subtitle">Active zone-based packet filter policy ({len(fw_rules)} rules loaded from synthetic fixture).</p>
      <div class="table-wrap">
        <table id="firewall-rules-table">
          <thead>
            <tr>
              <th>id</th>
              <th>zone_src</th>
              <th>zone_dst</th>
              <th>src_cidr</th>
              <th>dst_cidr</th>
              <th>protocol</th>
              <th>port</th>
              <th>action</th>
              <th>description</th>
            </tr>
          </thead>
          <tbody>
            {"".join(rows)}
          </tbody>
        </table>
      </div>
    </section>
    """
    return render_page("Firewall Rules", appliance, body, active_nav="firewall", authed=True)


class FirewallServer(ThreadingHTTPServer):
    allow_reuse_address = True

    def __init__(self, server_address: tuple[str, int], handler_cls, auth_cfg: dict, nat_rules: list[dict], fw_rules: list[dict]):
        super().__init__(server_address, handler_cls)
        self.auth_cfg = auth_cfg
        self.nat_rules = nat_rules
        self.fw_rules = fw_rules
        self.sessions: set[str] = set()


class FirewallHandler(BaseHTTPRequestHandler):
    server: FirewallServer

    def log_message(self, format: str, *args) -> None:
        sys.stderr.write(f"[fw-gui] {self.address_string()} - {format % args}\n")

    def _is_authenticated(self) -> bool:
        cookie_hdr = self.headers.get("Cookie", "")
        if not cookie_hdr:
            return False
        jar = SimpleCookie()
        jar.load(cookie_hdr)
        token = jar.get("fw_session")
        return bool(token and token.value in self.server.sessions)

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

    def _send_redirect(self, location: str, extra_headers: dict[str, str] | None = None) -> None:
        self.send_response(HTTPStatus.FOUND)
        self.send_header("Location", location)
        self.send_header("Content-Length", "0")
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()

    def do_GET(self) -> None:
        path = urlparse(self.path).path
        appliance = self.server.auth_cfg["appliance"]

        if path == "/health":
            payload = json.dumps({"status": "ok", "bind": BIND_HOST, "appliance": appliance["hostname"]}).encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return

        if path == "/":
            self._send_redirect("/nat" if self._is_authenticated() else "/login")
            return

        if path == "/login":
            if self._is_authenticated():
                self._send_redirect("/nat")
                return
            self._send_html(render_login(appliance))
            return

        if path == "/logout":
            cookie_hdr = self.headers.get("Cookie", "")
            if cookie_hdr:
                jar = SimpleCookie()
                jar.load(cookie_hdr)
                token = jar.get("fw_session")
                if token:
                    self.server.sessions.discard(token.value)
            self._send_redirect("/login", {"Set-Cookie": "fw_session=; Path=/; Max-Age=0; HttpOnly; SameSite=Lax"})
            return

        if path == "/nat":
            if not self._is_authenticated():
                self._send_redirect("/login")
                return
            self._send_html(render_nat(appliance, self.server.nat_rules))
            return

        if path == "/firewall":
            if not self._is_authenticated():
                self._send_redirect("/login")
                return
            self._send_html(render_firewall(appliance, self.server.fw_rules))
            return

        self._send_html(render_page("Not Found", appliance, "<section class='card'><h1>404 Not Found</h1></section>"), status=HTTPStatus.NOT_FOUND)

    def do_POST(self) -> None:
        path = urlparse(self.path).path
        appliance = self.server.auth_cfg["appliance"]

        if path == "/login":
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length).decode("utf-8", errors="replace")
            fields = parse_qs(raw, keep_blank_values=True)
            username = (fields.get("username") or [""])[0]
            password = (fields.get("password") or [""])[0]

            expected_user = self.server.auth_cfg["auth"]["username"]
            expected_pass = self.server.auth_cfg["auth"]["password"]

            if secrets.compare_digest(username, expected_user) and secrets.compare_digest(password, expected_pass):
                token = secrets.token_hex(24)
                self.server.sessions.add(token)
                self._send_redirect(
                    "/nat",
                    {"Set-Cookie": f"fw_session={token}; Path=/; HttpOnly; SameSite=Lax"},
                )
            else:
                self._send_html(render_login(appliance, "Invalid username or password."), status=HTTPStatus.UNAUTHORIZED)
            return

        self._send_html(render_page("Method Not Allowed", appliance, "<section class='card'><h1>405 Method Not Allowed</h1></section>"), status=HTTPStatus.METHOD_NOT_ALLOWED)


def main() -> None:
    parser = argparse.ArgumentParser(description="Synthetic Firewall Admin GUI Server (127.0.0.1 only)")
    parser.add_argument("--port", type=int, default=int(os.environ.get("FW_GUI_PORT", str(DEFAULT_PORT))))
    parser.add_argument("--fixtures-dir", type=Path, default=FIXTURES_DIR)
    args = parser.parse_args()

    auth_cfg, nat_rules, fw_rules = load_fixtures(args.fixtures_dir)
    srv = FirewallServer((BIND_HOST, args.port), FirewallHandler, auth_cfg, nat_rules, fw_rules)
    sys.stderr.write(f"[fw-gui] Listening on http://{BIND_HOST}:{args.port} (synthetic lab target only)\n")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


if __name__ == "__main__":
    main()
