#!/usr/bin/env python3
"""Lightweight FRR Declarative BGP REST API Agent (:8400) for OpenTofu IaC provisioning & drift checks."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import subprocess


def apply_bgp_config(cfg: dict):
    asn = int(cfg["local_asn"])
    rid = cfg["router_id"]
    peer_ip = cfg["peer_ip"]
    peer_asn = int(cfg["peer_asn"])
    adv = cfg["advertise"]
    desc = cfg["description"]

    cmds = [
        "configure terminal",
        f"router bgp {asn}",
        f" bgp router-id {rid}",
        " no bgp ebgp-requires-policy",
        f" neighbor {peer_ip} remote-as {peer_asn}",
        f" neighbor {peer_ip} description {desc}",
        f" no neighbor {peer_ip} shutdown",
        " address-family ipv4 unicast",
        f"  network {adv}",
        f"  neighbor {peer_ip} activate",
        " exit-address-family",
        "end",
        "write memory",
    ]
    vty_args = ["vtysh"]
    for c in cmds:
        vty_args.extend(["-c", c])
    res = subprocess.run(vty_args, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(res.stderr or res.stdout)


def read_bgp_state():
    summary = subprocess.check_output(["vtysh", "-c", "show bgp ipv4 unicast summary json"], text=True)
    running = subprocess.check_output(["vtysh", "-c", "show running-config"], text=True)
    return {"summary": json.loads(summary), "running_config": running}


class FrrApiHandler(BaseHTTPRequestHandler):
    def log_message(self, fmt, *args):
        return

    def _json(self, code, obj):
        body = json.dumps(obj, indent=2).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/health":
            self._json(200, {"status": "ok", "service": "frr-iac-agent"})
            return
        if self.path == "/api/v1/bgp":
            try:
                self._json(200, read_bgp_state())
            except Exception as exc:
                self._json(500, {"error": str(exc)})
            return
        self._json(404, {"error": "not_found"})

    def do_PUT(self):
        if self.path == "/api/v1/bgp":
            length = int(self.headers.get("Content-Length", "0"))
            cfg = json.loads(self.rfile.read(length).decode("utf-8"))
            try:
                apply_bgp_config(cfg)
                self._json(200, {"status": "applied", "local_asn": cfg["local_asn"], "peer_ip": cfg["peer_ip"]})
            except Exception as exc:
                self._json(500, {"error": str(exc)})
            return
        self._json(404, {"error": "not_found"})


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8400), FrrApiHandler).serve_forever()
