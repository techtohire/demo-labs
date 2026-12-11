#!/usr/bin/env python3
"""Reset and seed a realistic brownfield PAN-OS 11.0.2 baseline on fw-edge-01:
  - Interfaces ethernet1/1 (untrust), 1/2 (dmz), 1/3 (trust) & zones
  - 4 brownfield Address Objects
  - 1 brownfield Address Group (grp-dmz-web-servers)
  - 2 brownfield Services (svc-tcp-80, svc-tcp-443)
  - 1 brownfield Service Group (grp-web-ports)
  - 1 brownfield Security Rule (legacy-allow-icmp-diag)
  - Commits cleanly and removes any stale local Terraform state/tfvars.
"""
from __future__ import annotations

import os
import ssl
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

HOST = os.environ.get("PANOS_HOSTNAME", "192.0.2.50")
API_KEY = os.environ.get("PANOS_API_KEY", "")
CTX = ssl._create_unverified_context()
VSYS = "/config/devices/entry[@name='localhost.localdomain']/vsys/entry[@name='vsys1']"


def xml_api(params: dict[str, str], ignore_err: bool = False) -> ET.Element:
    p = dict(params)
    p["key"] = API_KEY
    data = urllib.parse.urlencode(p).encode("utf-8")
    req = urllib.request.Request(f"https://{HOST}/api/", data=data, method="POST")
    with urllib.request.urlopen(req, context=CTX, timeout=60) as resp:
        raw = resp.read().decode("utf-8")
    root = ET.fromstring(raw)
    if root.attrib.get("status") != "success" and not ignore_err:
        raise RuntimeError(f"PAN-OS API error: {raw[:500]}")
    return root


def cfg_set(xpath: str, element: str) -> None:
    xml_api({"type": "config", "action": "set", "xpath": xpath, "element": element})


def cfg_del(xpath: str) -> None:
    xml_api({"type": "config", "action": "delete", "xpath": xpath}, ignore_err=True)


def commit_and_wait() -> None:
    res = xml_api({"type": "commit", "cmd": "<commit></commit>"})
    job = res.findtext(".//job")
    if not job:
        print("Commit returned immediately (no pending changes).", flush=True)
        return
    print(f"PAN-OS commit job {job} started...", flush=True)
    for _ in range(90):
        st = xml_api({"type": "op", "cmd": f"<show><jobs><id>{job}</id></jobs></show>"})
        status = st.findtext(".//job/status") or ""
        result = st.findtext(".//job/result") or ""
        if status == "FIN":
            print(f"PAN-OS commit job {job} finished: result={result}", flush=True)
            if result != "OK":
                raise RuntimeError("Commit failed:\n" + ET.tostring(st, encoding="unicode"))
            return
        time.sleep(2.5)
    raise RuntimeError(f"Commit job {job} timed out")


def main() -> None:
    if not API_KEY:
        print("ERROR: PANOS_API_KEY not set.", file=sys.stderr)
        sys.exit(1)

    print("1) Clearing any post-Terraform rules, groups, services, and subnet objects...", flush=True)
    for r in [
        "inbound-ext-to-dmz-web",
        "inbound-ext-to-dmz-http",
        "inbound-ext-to-dmz-https",
        "deny-ext-to-dmz-admin",
        "internal-trust-to-dmz-web",
        "outbound-trust-to-untrust-web",
        "outbound-trust-to-untrust-dns",
        "deny-trust-telnet-outbound",
    ]:
        cfg_del(f"{VSYS}/rulebase/security/rules/entry[@name='{r}']")

    for sg in ["grp-blocked-legacy"]:
        cfg_del(f"{VSYS}/service-group/entry[@name='{sg}']")

    for s in ["svc-tcp-8080", "svc-udp-53", "svc-tcp-23"]:
        cfg_del(f"{VSYS}/service/entry[@name='{s}']")

    for ag in ["grp-trust-workstations", "grp-untrust-nets"]:
        cfg_del(f"{VSYS}/address-group/entry[@name='{ag}']")

    for a in ["net-203-0-113-0-24", "net-192-0-2-128-25"]:
        cfg_del(f"{VSYS}/address/entry[@name='{a}']")

    print("2) Ensuring 4 brownfield address objects exist...", flush=True)
    addrs = [
        ("legacy-dmz-web-01", "198.51.100.20/32", "Brownfield DMZ web server"),
        ("legacy-corp-desktop-01", "192.0.2.140/32", "Brownfield internal corp desktop"),
        ("legacy-ext-client-01", "203.0.113.10/32", "Brownfield external test client"),
        ("legacy-dns-resolver", "203.0.113.53/32", "Brownfield external lab DNS resolver"),
    ]
    for name, cidr, desc in addrs:
        cfg_set(
            f"{VSYS}/address",
            f"<entry name='{name}'><ip-netmask>{cidr}</ip-netmask><description>{desc}</description></entry>",
        )

    print("3) Ensuring brownfield address group 'grp-dmz-web-servers' exists...", flush=True)
    cfg_set(
        f"{VSYS}/address-group",
        (
            "<entry name='grp-dmz-web-servers'>"
            "<static><member>legacy-dmz-web-01</member></static>"
            "<description>Brownfield DMZ web server tier</description>"
            "</entry>"
        ),
    )

    print("4) Ensuring brownfield services (svc-tcp-80, svc-tcp-443) and service group (grp-web-ports) exist...", flush=True)
    for sname, port, desc in [
        ("svc-tcp-80", "80", "Brownfield HTTP service TCP/80"),
        ("svc-tcp-443", "443", "Brownfield HTTPS service TCP/443"),
    ]:
        cfg_set(
            f"{VSYS}/service",
            f"<entry name='{sname}'><protocol><tcp><port>{port}</port></tcp></protocol><description>{desc}</description></entry>",
        )
    cfg_set(
        f"{VSYS}/service-group",
        "<entry name='grp-web-ports'><members><member>svc-tcp-80</member><member>svc-tcp-443</member></members></entry>",
    )

    print("5) Ensuring brownfield security rule 'legacy-allow-icmp-diag' uses grp-dmz-web-servers...", flush=True)
    cfg_del(f"{VSYS}/rulebase/security/rules/entry[@name='legacy-allow-icmp-diag']")
    cfg_set(
        f"{VSYS}/rulebase/security/rules",
        (
            "<entry name='legacy-allow-icmp-diag'>"
            "<rule-type>universal</rule-type>"
            "<from><member>trust</member></from>"
            "<to><member>dmz</member></to>"
            "<source><member>legacy-corp-desktop-01</member></source>"
            "<destination><member>grp-dmz-web-servers</member></destination>"
            "<application><member>ping</member></application>"
            "<service><member>application-default</member></service>"
            "<action>allow</action>"
            "<description>Brownfield pre-Terraform ICMP diagnostic rule</description>"
            "</entry>"
        ),
    )

    print("6) Committing clean brownfield baseline to fw-edge-01...", flush=True)
    commit_and_wait()

    tf_dir = os.path.expanduser("~/panos-lab-v2/terraform")
    if os.path.isdir(tf_dir):
        for fn in ("terraform.tfstate", "terraform.tfstate.backup", "generated_rules.auto.tfvars.json"):
            p = os.path.join(tf_dir, fn)
            if os.path.exists(p):
                os.remove(p)

    print("BROWNFIELD_V2_READY", flush=True)


if __name__ == "__main__":
    main()
