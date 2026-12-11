#!/usr/bin/env python3
"""Seed fw-edge-01 (PA-VM 11.0.2) with a realistic messy brownfield rulebase for AI + MCP auditing.

Introduces 5 realistic enterprise firewall hygiene & security flaws (RFC 5737 lab only):
  1. CRITICAL any/any exposure: 'temp-emergency-any-any' (untrust -> dmz, any/any/any/any allow, no log-end)
     -> exposes DMZ Admin port 8080 directly to Untrust AND shadows rules #3 and #4!
  2. HIGH shadowed allow & CRITICAL shadowed deny: 'inbound-ext-to-dmz-web' and 'deny-ext-to-dmz-admin'
     sitting beneath 'temp-emergency-any-any' (0 hits because #2 swallows all untrust->dmz packets!).
  3. HIGH cleartext insecure protocol shadowing deny: 'legacy-allow-telnet-debug' (trust -> untrust tcp/23 allow)
     sitting above 'deny-trust-telnet-outbound'.
  4. MEDIUM zero-hit stale policy: 'stale-2022-migration-rule' (trust -> dmz tcp/8080 allow, 0 hits).
  5. LOW/MEDIUM object bloat: 2 unused orphan addresses ('old-decomm-app-2023', 'temp-vendor-jumpbox'),
     1 duplicate IP address ('dup-dmz-web-server' = 198.51.100.20/32), and 1 unused service ('svc-tcp-3389-old').
"""
import os
import ssl
import subprocess
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

HOST = os.environ.get("PANOS_HOSTNAME", "192.0.2.50")
KEY = os.environ["PANOS_API_KEY"]
CTX = ssl._create_unverified_context()
VSYS = "/config/devices/entry[@name='localhost.localdomain']/vsys/entry[@name='vsys1']"


def api(params: dict[str, str]) -> ET.Element:
    p = dict(params)
    p["key"] = KEY
    data = urllib.parse.urlencode(p).encode("utf-8")
    req = urllib.request.Request(f"https://{HOST}/api/", data=data, method="POST")
    with urllib.request.urlopen(req, context=CTX, timeout=60) as r:
        raw = r.read().decode("utf-8")
    root = ET.fromstring(raw)
    if root.attrib.get("status") != "success":
        raise RuntimeError(f"PAN-OS API error: {raw[:400]}")
    return root


def commit_and_wait() -> None:
    res = api({"type": "commit", "cmd": "<commit><description>Seed messy brownfield firewall for AI MCP audit lab</description></commit>"})
    job = res.findtext(".//job")
    if not job:
        print("No pending changes to commit.")
        return
    print(f"PAN-OS commit job {job} started...")
    for _ in range(90):
        st = api({"type": "op", "cmd": f"<show><jobs><id>{job}</id></jobs></show>"})
        status = st.findtext(".//job/status") or ""
        result = st.findtext(".//job/result") or ""
        if status == "FIN":
            print(f"PAN-OS commit job {job} finished: result={result}")
            if result != "OK":
                raise RuntimeError("Commit failed: " + ET.tostring(st, encoding="unicode"))
            return
        time.sleep(2)
    raise RuntimeError("Commit timed out")


def main() -> None:
    print("1) Replacing vsys1 address objects (6 active + 2 unused orphans + 1 duplicate IP)...")
    addr_xml = """<address>
      <entry name="legacy-corp-desktop-01"><ip-netmask>192.0.2.140/32</ip-netmask><description>Brownfield internal corp desktop</description></entry>
      <entry name="legacy-dmz-web-01"><ip-netmask>198.51.100.20/32</ip-netmask><description>Brownfield DMZ web server</description></entry>
      <entry name="legacy-dns-resolver"><ip-netmask>203.0.113.53/32</ip-netmask><description>Brownfield external lab DNS resolver</description></entry>
      <entry name="legacy-ext-client-01"><ip-netmask>203.0.113.10/32</ip-netmask><description>Brownfield external test client</description></entry>
      <entry name="net-192-0-2-128-25"><ip-netmask>192.0.2.128/25</ip-netmask><description>Internal trust corporate subnet</description></entry>
      <entry name="net-203-0-113-0-24"><ip-netmask>203.0.113.0/24</ip-netmask><description>External untrust RFC 5737 subnet</description></entry>
      <entry name="old-decomm-app-2023"><ip-netmask>198.51.100.88/32</ip-netmask><description>Decommissioned 2023 app server (unused orphan)</description></entry>
      <entry name="temp-vendor-jumpbox"><ip-netmask>203.0.113.99/32</ip-netmask><description>Old vendor jumpbox (unused orphan)</description></entry>
      <entry name="dup-dmz-web-server"><ip-netmask>198.51.100.20/32</ip-netmask><description>Duplicate IP object for dmz-web-01</description></entry>
    </address>"""
    api({"type": "config", "action": "edit", "xpath": f"{VSYS}/address", "element": addr_xml})

    print("2) Replacing vsys1 address groups (3 groups)...")
    grp_xml = """<address-group>
      <entry name="grp-dmz-web-servers"><static><member>legacy-dmz-web-01</member></static><description>DMZ web server tier</description></entry>
      <entry name="grp-trust-workstations"><static><member>legacy-corp-desktop-01</member><member>net-192-0-2-128-25</member></static><description>Trust desktop and workstation range</description></entry>
      <entry name="grp-untrust-nets"><static><member>legacy-ext-client-01</member><member>net-203-0-113-0-24</member></static><description>External untrust lab networks</description></entry>
    </address-group>"""
    api({"type": "config", "action": "edit", "xpath": f"{VSYS}/address-group", "element": grp_xml})

    print("3) Replacing vsys1 services (5 active + 1 unused svc-tcp-3389-old) & service groups...")
    svc_xml = """<service>
      <entry name="svc-tcp-23"><protocol><tcp><port>23</port></tcp></protocol><description>Legacy cleartext Telnet</description></entry>
      <entry name="svc-tcp-80"><protocol><tcp><port>80</port></tcp></protocol><description>HTTP web service</description></entry>
      <entry name="svc-tcp-443"><protocol><tcp><port>443</port></tcp></protocol><description>HTTPS TLS web service</description></entry>
      <entry name="svc-tcp-8080"><protocol><tcp><port>8080</port></tcp></protocol><description>DMZ internal admin panel port</description></entry>
      <entry name="svc-udp-53"><protocol><udp><port>53</port></udp></protocol><description>DNS lookup service</description></entry>
      <entry name="svc-tcp-3389-old"><protocol><tcp><port>3389</port></tcp></protocol><description>Unused legacy RDP port</description></entry>
    </service>"""
    api({"type": "config", "action": "edit", "xpath": f"{VSYS}/service", "element": svc_xml})

    sg_xml = """<service-group>
      <entry name="grp-web-ports"><members><member>svc-tcp-80</member><member>svc-tcp-443</member></members></entry>
      <entry name="grp-blocked-legacy"><members><member>svc-tcp-23</member></members></entry>
    </service-group>"""
    api({"type": "config", "action": "edit", "xpath": f"{VSYS}/service-group", "element": sg_xml})

    print("4) Replacing vsys1 security rulebase with 10 messy brownfield rules...")
    rules_xml = """<rules>
      <entry name="legacy-allow-icmp-diag">
        <rule-type>universal</rule-type><from><member>trust</member></from><to><member>dmz</member></to>
        <source><member>legacy-corp-desktop-01</member></source><destination><member>grp-dmz-web-servers</member></destination>
        <application><member>ping</member></application><service><member>application-default</member></service>
        <action>allow</action><log-end>yes</log-end><description>Brownfield pre-NetBox ICMP diagnostic rule</description>
      </entry>
      <entry name="temp-emergency-any-any">
        <rule-type>universal</rule-type><from><member>untrust</member></from><to><member>dmz</member></to>
        <source><member>any</member></source><destination><member>any</member></destination>
        <application><member>any</member></application><service><member>any</member></service>
        <action>allow</action><log-end>no</log-end><description>Emergency troubleshooting ticket 2024 - REMOVE AFTER FIX</description>
      </entry>
      <entry name="inbound-ext-to-dmz-web">
        <rule-type>universal</rule-type><from><member>untrust</member></from><to><member>dmz</member></to>
        <source><member>legacy-ext-client-01</member></source><destination><member>grp-dmz-web-servers</member></destination>
        <application><member>any</member></application><service><member>grp-web-ports</member></service>
        <action>allow</action><log-end>yes</log-end><description>[NETBOX-01] Inbound HTTP/HTTPS to DMZ web group</description>
      </entry>
      <entry name="deny-ext-to-dmz-admin">
        <rule-type>universal</rule-type><from><member>untrust</member></from><to><member>dmz</member></to>
        <source><member>net-203-0-113-0-24</member></source><destination><member>grp-dmz-web-servers</member></destination>
        <application><member>any</member></application><service><member>svc-tcp-8080</member></service>
        <action>deny</action><log-end>yes</log-end><description>[NETBOX-02] Block untrust access to DMZ admin port 8080</description>
      </entry>
      <entry name="internal-trust-to-dmz-web">
        <rule-type>universal</rule-type><from><member>trust</member></from><to><member>dmz</member></to>
        <source><member>legacy-corp-desktop-01</member></source><destination><member>grp-dmz-web-servers</member></destination>
        <application><member>any</member></application><service><member>grp-web-ports</member></service>
        <action>allow</action><log-end>yes</log-end><description>[NETBOX-03] Internal corp desktop access to DMZ web server</description>
      </entry>
      <entry name="outbound-trust-to-untrust-web">
        <rule-type>universal</rule-type><from><member>trust</member></from><to><member>untrust</member></to>
        <source><member>legacy-corp-desktop-01</member></source><destination><member>legacy-ext-client-01</member></destination>
        <application><member>any</member></application><service><member>grp-web-ports</member></service>
        <action>allow</action><log-end>yes</log-end><description>[NETBOX-04] Corp desktop outbound HTTP/HTTPS web access</description>
      </entry>
      <entry name="outbound-trust-to-untrust-dns">
        <rule-type>universal</rule-type><from><member>trust</member></from><to><member>untrust</member></to>
        <source><member>legacy-corp-desktop-01</member></source><destination><member>legacy-dns-resolver</member></destination>
        <application><member>any</member></application><service><member>svc-udp-53</member></service>
        <action>allow</action><log-end>yes</log-end><description>[NETBOX-05] Corp desktop outbound DNS lookup</description>
      </entry>
      <entry name="legacy-allow-telnet-debug">
        <rule-type>universal</rule-type><from><member>trust</member></from><to><member>untrust</member></to>
        <source><member>grp-trust-workstations</member></source><destination><member>grp-untrust-nets</member></destination>
        <application><member>any</member></application><service><member>svc-tcp-23</member></service>
        <action>allow</action><log-end>no</log-end><description>Temporary legacy Telnet debug permit (insecure cleartext)</description>
      </entry>
      <entry name="deny-trust-telnet-outbound">
        <rule-type>universal</rule-type><from><member>trust</member></from><to><member>untrust</member></to>
        <source><member>grp-trust-workstations</member></source><destination><member>grp-untrust-nets</member></destination>
        <application><member>any</member></application><service><member>grp-blocked-legacy</member></service>
        <action>deny</action><log-end>yes</log-end><description>[NETBOX-06] Explicitly block cleartext Telnet outbound</description>
      </entry>
      <entry name="stale-2022-migration-rule">
        <rule-type>universal</rule-type><from><member>trust</member></from><to><member>untrust</member></to>
        <source><member>legacy-corp-desktop-01</member></source><destination><member>legacy-dns-resolver</member></destination>
        <application><member>any</member></application><service><member>svc-tcp-8080</member></service>
        <action>allow</action><log-end>yes</log-end><description>Temporary 2022 migration rule - remove after cutover (zero hits)</description>
      </entry>
    </rules>"""
    api({"type": "config", "action": "edit", "xpath": f"{VSYS}/rulebase/security/rules", "element": rules_xml})

    print("5) Committing messy brownfield configuration to fw-edge-01...")
    commit_and_wait()

    print("6) Resetting hit counters & generating realistic baseline traffic on active rules...")
    api({"type": "op", "cmd": "<clear><rule-hit-count><vsys><vsys-name><entry name='vsys1'><rule-base><entry name='security'><rules><all/></rules></entry></rule-base></entry></vsys-name></vsys></rule-hit-count></clear>"})
    time.sleep(2)

    # Fire live packets from GNS3 zone hosts so active rules get real non-zero hits
    # while shadowed rules (#3, #4, #9) and stale rule (#10) stay genuinely at hit_count=0!
    out = subprocess.check_output(["docker", "ps", "--format", "{{.ID}} {{.Names}}"], text=True)
    cids = {}
    for line in out.splitlines():
        cid, name = line.split(" ", 1)
        for tag in ("ext-client-01", "corp-desktop-01"):
            if tag in name:
                cids[tag] = cid
    if "ext-client-01" in cids:
        # Ensure harmless lab TCP/23 test socket is listening on ext-client-01 so Telnet policy shadowing is provable live
        tcp23_cmd = (
            "python3 -c 'import socket,threading; s=socket.socket(); "
            "s.setsockopt(socket.SOL_SOCKET,socket.SO_REUSEADDR,1); s.bind((\"0.0.0.0\",23)); s.listen(5)\n"
            "while True:\n c,_=s.accept(); c.sendall(b\"LAB-TCP23\\n\"); c.close()' >/dev/null 2>&1"
        )
        subprocess.run(["docker", "exec", cids["ext-client-01"], "sh", "-c", "pkill -f 'LAB-TCP23' 2>/dev/null || true"], check=False)
        subprocess.run(["docker", "exec", "-d", cids["ext-client-01"], "sh", "-c", tcp23_cmd], check=False)
        time.sleep(1)
        subprocess.run(["docker", "exec", cids["ext-client-01"], "sh", "-c", "curl -sS -m 3 -o /dev/null http://198.51.100.20/; curl -skS -m 3 -o /dev/null https://198.51.100.20/; curl -sS -m 3 -o /dev/null http://198.51.100.20:8080/"], check=False)
    if "corp-desktop-01" in cids:
        subprocess.run(["docker", "exec", cids["corp-desktop-01"], "sh", "-c", "ping -c 1 -W 2 198.51.100.20 >/dev/null 2>&1 || true; curl -skS -m 3 -o /dev/null https://198.51.100.20/; curl -sS -m 3 -o /dev/null http://203.0.113.10/; nc -z -w 2 203.0.113.10 23 >/dev/null 2>&1 || true"], check=False)

    print("MESSY_BROWNFIELD_READY")


if __name__ == "__main__":
    main()
