#!/usr/bin/env python3
import json
import shutil
import subprocess
from http.server import HTTPServer, BaseHTTPRequestHandler

IPT_RESTORE = shutil.which("iptables-nft-restore") or shutil.which("iptables-restore")
STATE = {"applied_count": 0, "last_policy": ""}


def build_restore_table(aerleon_ipt_text):
    lines = [
        "*filter",
        ":INPUT ACCEPT [0:0]",
        ":OUTPUT ACCEPT [0:0]",
        ":FORWARD DROP [0:0]",
        "-A FORWARD -m conntrack --ctstate ESTABLISHED,RELATED -j ACCEPT",
    ]
    for raw in aerleon_ipt_text.splitlines():
        s = raw.strip()
        if not s or s.startswith("#") or s.startswith("-P "):
            continue
        # Convert legacy "-m state --state" to conntrack for modern nf_tables compatibility
        s = s.replace("-m state --state", "-m conntrack --ctstate")
        lines.append(s)
    lines.append("COMMIT")
    return "\n".join(lines) + "\n"


class FWAgentHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        if self.path != "/apply":
            self.send_response(404)
            self.end_headers()
            return
        n = int(self.headers.get("Content-Length", "0"))
        body = json.loads(self.rfile.read(n).decode() or "{}")
        ipt_text = body.get("iptables_rules", "")
        policy_name = body.get("policy_name", "unknown")
        table = build_restore_table(ipt_text)
        p = subprocess.run([IPT_RESTORE], input=table, capture_output=True, text=True)
        if p.returncode != 0:
            raw = json.dumps({"ok": False, "error": p.stderr, "table": table}).encode()
            self.send_response(500)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return
        STATE["applied_count"] += 1
        STATE["last_policy"] = policy_name
        raw = json.dumps({"ok": True, "policy_name": policy_name, "applied_count": STATE["applied_count"]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    HTTPServer.allow_reuse_address = True
    HTTPServer(("10.138.10.1", 9000), FWAgentHandler).serve_forever()
