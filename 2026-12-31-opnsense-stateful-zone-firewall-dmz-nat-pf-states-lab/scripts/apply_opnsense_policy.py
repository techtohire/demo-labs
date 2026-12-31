#!/usr/bin/env python3
"""
Apply, roll back, or restore the OPNsense 26.7 3-Zone Stateful Firewall policy
using OPNsense's native MVC REST API (/api/firewall/d_nat and /api/firewall/filter).

Environment variables (no hardcoded IPs or secrets):
  OPNSENSE_URL  (default: https://10.90.10.1)
  OPNSENSE_USER (default: root)
  OPNSENSE_PASS (default: opnsense)
"""
import argparse
import http.cookiejar
import json
import os
import re
import ssl
import sys
import urllib.parse
import urllib.request
from pathlib import Path

BASE_URL = os.environ.get("OPNSENSE_URL", "https://10.90.10.1").rstrip("/")
USER = os.environ.get("OPNSENSE_USER", "root")
PASS = os.environ.get("OPNSENSE_PASS", "opnsense")
POLICY_FILE = Path(__file__).resolve().parent.parent / "configs" / "opnsense-3zone-policy.json"


class OPNsenseClient:
    def __init__(self, base_url: str, username: str, password: str):
        self.base_url = base_url
        ctx = ssl._create_unverified_context()
        self.cj = http.cookiejar.CookieJar()
        self.opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self.cj),
            urllib.request.HTTPSHandler(context=ctx),
        )
        html = self.opener.open(f"{self.base_url}/", timeout=15).read().decode("utf-8", "ignore")
        m = re.search(r'<input[^>]+type="hidden"[^>]+name="([^"]+)"[^>]+value="([^"]+)"', html)
        if not m:
            raise RuntimeError("Could not find OPNsense login CSRF token")
        form = urllib.parse.urlencode({
            "usernamefld": username,
            "passwordfld": password,
            "login": "1",
            m.group(1): m.group(2),
        }).encode()
        self.opener.open(f"{self.base_url}/", data=form, timeout=15).read()
        ui = self.opener.open(f"{self.base_url}/ui/firewall/filter", timeout=15).read().decode("utf-8", "ignore")
        tm = re.search(r'X-CSRFToken["\']\s*,\s*["\']([^"\']+)', ui)
        if not tm:
            raise RuntimeError("Could not extract OPNsense MVC X-CSRFToken after login")
        self.csrf = tm.group(1)

    def get_json(self, path: str) -> dict:
        raw = self.opener.open(f"{self.base_url}{path}", timeout=20).read().decode("utf-8", "ignore")
        return json.loads(raw)

    def post_json(self, path: str, payload: dict | None = None) -> dict:
        data = json.dumps(payload or {}).encode()
        req = urllib.request.Request(
            f"{self.base_url}{path}",
            data=data,
            headers={
                "Content-Type": "application/json",
                "X-CSRFToken": self.csrf,
                "Referer": f"{self.base_url}/ui/firewall/filter",
            },
        )
        raw = self.opener.open(req, timeout=25).read().decode("utf-8", "ignore")
        return json.loads(raw)

    def clear_managed_rules(self):
        # Remove only rules managed by this lab (preserve OPNsense default LAN rules & anti-lockout)
        managed_prefixes = (
            "DMZ-BASELINE-",
            "ALLOW WAN HTTP",
            "BLOCK DMZ ",
            "DNAT WAN HTTP",
            "TEMP-ROLLBACK-",
        )
        filt = self.get_json("/api/firewall/filter/search_rule?rowCount=200")
        for row in filt.get("rows", []):
            descr = row.get("description", "") or ""
            uuid = row.get("uuid", "")
            if uuid and "-" in uuid and any(descr.startswith(p) for p in managed_prefixes):
                self.post_json(f"/api/firewall/filter/del_rule/{uuid}", {})
        dnat = self.get_json("/api/firewall/d_nat/search_rule?rowCount=200")
        for row in dnat.get("rows", []):
            descr = row.get("descr", "") or ""
            uuid = row.get("uuid", "")
            if uuid and "-" in uuid and any(descr.startswith(p) for p in managed_prefixes):
                self.post_json(f"/api/firewall/d_nat/del_rule/{uuid}", {})


def main():
    ap = argparse.ArgumentParser(description="OPNsense 26.7 3-Zone Policy Controller")
    ap.add_argument(
        "--mode",
        required=True,
        choices=("baseline", "enforce", "rollback-dmz-egress", "restore-dmz-egress"),
    )
    args = ap.parse_args()
    policy = json.loads(POLICY_FILE.read_text(encoding="utf-8"))
    cli = OPNsenseClient(BASE_URL, USER, PASS)

    if args.mode == "baseline":
        cli.clear_managed_rules()
        res = cli.post_json("/api/firewall/filter/add_rule", {
            "rule": {
                "enabled": "1",
                "sequence": "50",
                "action": "pass",
                "quick": "1",
                "interface": "opt1",
                "direction": "in",
                "ipprotocol": "inet",
                "protocol": "any",
                "source_net": "10.90.50.0/24",
                "destination_net": "any",
                "log": "1",
                "description": "DMZ-BASELINE-ALLOW-ANY (Unprotected Egress Baseline)",
            }
        })
        ap_res = cli.post_json("/api/firewall/filter/apply", {})
        print(json.dumps({"mode": "baseline", "added": res, "apply": ap_res}, indent=2))

    elif args.mode == "enforce":
        cli.clear_managed_rules()
        added_dnat = []
        for dr in policy["dnat_rules"]:
            r = cli.post_json("/api/firewall/d_nat/add_rule", {
                "rule": {
                    "disabled": "0",
                    "interface": dr["interface"],
                    "ipprotocol": dr["ipprotocol"],
                    "protocol": dr["protocol"],
                    "destination": {"network": dr["destination_network"], "port": dr["destination_port"]},
                    "target": dr["target"],
                    "local-port": dr["local_port"],
                    "log": dr["log"],
                    "descr": dr["descr"],
                }
            })
            added_dnat.append({"descr": dr["descr"], **r})
        added_filter = []
        for fr in policy["filter_rules"]:
            rule_obj = {
                "enabled": "1",
                "sequence": fr["sequence"],
                "action": fr["action"],
                "quick": fr["quick"],
                "interface": fr["interface"],
                "direction": fr["direction"],
                "ipprotocol": fr["ipprotocol"],
                "protocol": fr["protocol"],
                "source_net": fr["source_net"],
                "destination_net": fr["destination_net"],
                "log": fr["log"],
                "description": fr["description"],
            }
            if fr.get("destination_port"):
                rule_obj["destination_port"] = fr["destination_port"]
            r = cli.post_json("/api/firewall/filter/add_rule", {"rule": rule_obj})
            added_filter.append({"description": fr["description"], **r})
        ap_dnat = cli.post_json("/api/firewall/d_nat/apply", {})
        ap_filt = cli.post_json("/api/firewall/filter/apply", {})
        print(json.dumps({
            "mode": "enforce",
            "dnat_rules": added_dnat,
            "filter_rules": added_filter,
            "apply_dnat": ap_dnat,
            "apply_filter": ap_filt,
        }, indent=2))

    elif args.mode in ("rollback-dmz-egress", "restore-dmz-egress"):
        # Surgically toggle ONLY the DMZ Egress / Reverse-Shell rule (keeping rule definition + LAN block intact!)
        # For rollback to permit WAN :4444 while keeping BLOCK DMZ Lateral Pivot to LAN (seq 20) active,
        # we disable the seq 30 block rule and add/toggle a seq 35 temporary maintenance pass rule on opt1->WAN,
        # then on restore we re-enable seq 30 and disable seq 35 — demonstrating real OPNsense top-down rule rollback!
        filt = cli.get_json("/api/firewall/filter/search_rule?rowCount=200")
        egress_uuid = None
        temp_uuid = None
        for row in filt.get("rows", []):
            descr = row.get("description", "") or ""
            if descr.startswith("BLOCK DMZ Egress"):
                egress_uuid = row["uuid"]
            elif descr.startswith("TEMP-ROLLBACK-"):
                temp_uuid = row["uuid"]
        if not egress_uuid:
            raise SystemExit("ERROR: BLOCK DMZ Egress rule not found — run --mode enforce first")
        if args.mode == "rollback-dmz-egress":
            t1 = cli.post_json(f"/api/firewall/filter/toggle_rule/{egress_uuid}/0", {})
            if temp_uuid:
                t2 = cli.post_json(f"/api/firewall/filter/toggle_rule/{temp_uuid}/1", {})
            else:
                t2 = cli.post_json("/api/firewall/filter/add_rule", {
                    "rule": {
                        "enabled": "1",
                        "sequence": "35",
                        "action": "pass",
                        "quick": "1",
                        "interface": "opt1",
                        "direction": "in",
                        "ipprotocol": "inet",
                        "protocol": "tcp",
                        "source_net": "10.90.50.0/24",
                        "destination_net": "198.51.100.0/24",
                        "log": "1",
                        "description": "TEMP-ROLLBACK-DMZ-WAN-MAINTENANCE (Surgical Rollback Test)",
                    }
                })
            ap_filt = cli.post_json("/api/firewall/filter/apply", {})
            print(json.dumps({"mode": args.mode, "egress_block_disabled": t1, "temp_pass": t2, "apply": ap_filt}, indent=2))
        else:
            t1 = cli.post_json(f"/api/firewall/filter/toggle_rule/{egress_uuid}/1", {})
            t2 = cli.post_json(f"/api/firewall/filter/del_rule/{temp_uuid}", {}) if temp_uuid else {"status": "none"}
            ap_filt = cli.post_json("/api/firewall/filter/apply", {})
            print(json.dumps({"mode": args.mode, "egress_block_restored": t1, "temp_pass_removed": t2, "apply": ap_filt}, indent=2))


if __name__ == "__main__":
    main()
