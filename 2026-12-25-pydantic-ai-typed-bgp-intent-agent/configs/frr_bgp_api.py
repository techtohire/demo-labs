#!/usr/bin/env python3
"""configs/frr_bgp_api.py — Authenticated FRR BGP Control-Plane API (:8080) on Core-FRR-Router."""
import ipaddress
import json
import os
import subprocess
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

API_TOKEN = os.environ.get("BGP_API_TOKEN", "PydanticAIBGPGuardToken2026")
LEDGER = Path("/var/log/frr-ai-changes.jsonl")


def vtysh_json(cmd: str) -> dict:
    res = subprocess.run(["vtysh", "-c", cmd], capture_output=True, text=True)
    raw = res.stdout
    idx = raw.find("{")
    if idx == -1:
        return {}
    obj, _ = json.JSONDecoder().raw_decode(raw[idx:])
    return obj


class Handler(BaseHTTPRequestHandler):
    def _send(self, code: int, obj: dict):
        body = json.dumps(obj, indent=2).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _authed(self) -> bool:
        return self.headers.get("Authorization", "") == f"Bearer {API_TOKEN}"

    def do_GET(self):
        if self.path == "/health":
            self._send(200, {"status": "ok", "router": "Core-FRR-Router", "asn": 65101})
            return
        if not self._authed():
            self._send(401, {"error": "unauthorized"})
            return
        if self.path == "/bgp/state":
            rib = vtysh_json("show bgp ipv4 unicast json")
            routes = sorted(rib.get("routes", {}).keys())
            self._send(200, {"router": "Core-FRR-Router", "asn": 65101, "advertised_prefixes": routes})
            return
        if self.path == "/ledger":
            rows = [json.loads(l) for l in LEDGER.read_text().splitlines() if l.strip()] if LEDGER.exists() else []
            self._send(200, {"entries": rows, "count": len(rows)})
            return
        self._send(404, {"error": "not_found"})

    def do_POST(self):
        if not self._authed():
            self._send(401, {"error": "unauthorized"})
            return
        if self.path != "/bgp/advertise":
            self._send(404, {"error": "not_found"})
            return
        length = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(length).decode())
        asn = body.get("asn")
        prefix = body.get("prefix", "")
        reason = body.get("reason", "")

        # Server-side defense-in-depth guardrail (never trust client alone!)
        try:
            net = ipaddress.IPv4Network(prefix, strict=True)
        except Exception:
            self._send(400, {"decision": "REJECTED", "error": "invalid_cidr"})
            return

        if asn != 65101 or net.prefixlen < 24 or str(net) == "0.0.0.0/0":
            rec = {"ts": int(time.time()), "src": self.client_address[0], "asn": asn, "prefix": prefix, "decision": "REJECTED", "reason": "server_guardrail_violation"}
            with LEDGER.open("a") as fh:
                fh.write(json.dumps(rec) + "\n")
            self._send(403, rec)
            return

        res = subprocess.run(
            [
                "vtysh", "-c", "configure terminal",
                "-c", "router bgp 65101",
                "-c", "address-family ipv4 unicast",
                "-c", f"network {str(net)}",
                "-c", "exit-address-family", "-c", "end",
            ],
            capture_output=True, text=True,
        )
        ok = (res.returncode == 0)
        rec = {"ts": int(time.time()), "src": self.client_address[0], "asn": asn, "prefix": str(net), "reason": reason, "decision": "APPLIED" if ok else "ERROR"}
        with LEDGER.open("a") as fh:
            fh.write(json.dumps(rec) + "\n")
        self._send(200 if ok else 500, rec)

    def log_message(self, fmt, *args):
        pass


if __name__ == "__main__":
    HTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
