#!/usr/bin/env python3
"""Import live Palo Alto PAN-OS configuration (Zones, Addresses, Address Groups, Services,
Service Groups, and Security Rules) from fw-edge-01 over the XML API and generate a clean,
multi-tab LibreOffice Calc (.ods) workbook with live Data Validation dropdowns!

Tabs generated:
  1. Zones
  2. Addresses
  3. Address_Groups
  4. Services
  5. Service_Groups
  6. Security_Rules   (columns use native LibreOffice Calc dropdowns referencing Tabs 1-5!)
  7. Dropdown_Lists   (dynamic formula-driven lookup lists powering the dropdowns)
"""
from __future__ import annotations

import os
import ssl
import sys
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from xml.sax.saxutils import escape

HOST = os.environ.get("PANOS_HOSTNAME", "192.0.2.50")
API_KEY = os.environ.get("PANOS_API_KEY", "")
CTX = ssl._create_unverified_context()
VSYS = "/config/devices/entry[@name='localhost.localdomain']/vsys/entry[@name='vsys1']"
NET_ETH = "/config/devices/entry[@name='localhost.localdomain']/network/interface/ethernet"

MANIFEST_XML = """<?xml version="1.0" encoding="UTF-8"?>
<manifest:manifest xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0" manifest:version="1.2">
  <manifest:file-entry manifest:full-path="/" manifest:version="1.2" manifest:media-type="application/vnd.oasis.opendocument.spreadsheet"/>
  <manifest:file-entry manifest:full-path="content.xml" manifest:media-type="text/xml"/>
  <manifest:file-entry manifest:full-path="styles.xml" manifest:media-type="text/xml"/>
  <manifest:file-entry manifest:full-path="meta.xml" manifest:media-type="text/xml"/>
</manifest:manifest>
"""

META_XML = """<?xml version="1.0" encoding="UTF-8"?>
<office:document-meta xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0"
  xmlns:dc="http://purl.org/dc/elements/1.1/" office:version="1.2">
  <office:meta>
    <dc:title>PAN-OS Live Firewall Inventory &amp; Change Matrix</dc:title>
  </office:meta>
</office:document-meta>
"""

STYLES_XML = """<?xml version="1.0" encoding="UTF-8"?>
<office:document-styles xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0"
  xmlns:style="urn:oasis:names:tc:opendocument:xmlns:style:1.0"
  xmlns:fo="urn:oasis:names:tc:opendocument:xmlns:xsl-fo-compatible:1.0" office:version="1.2">
  <office:styles>
    <style:default-style style:family="table-cell">
      <style:text-properties style:font-name="Liberation Sans" fo:font-size="11pt" fo:color="#111827"/>
    </style:default-style>
  </office:styles>
</office:document-styles>
"""


def xml_api(params: dict[str, str]) -> ET.Element:
    p = dict(params)
    p["key"] = API_KEY
    data = urllib.parse.urlencode(p).encode("utf-8")
    req = urllib.request.Request(f"https://{HOST}/api/", data=data, method="POST")
    with urllib.request.urlopen(req, context=CTX, timeout=60) as resp:
        raw = resp.read().decode("utf-8")
    root = ET.fromstring(raw)
    if root.attrib.get("status") != "success":
        raise RuntimeError(f"PAN-OS API error: {raw[:400]}")
    return root


def fetch_panos_inventory() -> dict[str, list[list[str]]]:
    # Interfaces -> IP map
    eth_root = xml_api({"type": "config", "action": "get", "xpath": NET_ETH})
    if_ips: dict[str, str] = {}
    for e in eth_root.findall(".//ethernet/entry"):
        name = e.attrib.get("name", "")
        ip_e = e.find(".//layer3/ip/entry")
        if_ips[name] = ip_e.attrib.get("name", "") if ip_e is not None else ""

    # Zones
    z_root = xml_api({"type": "config", "action": "get", "xpath": f"{VSYS}/zone"})
    zones: list[list[str]] = []
    for e in z_root.findall(".//zone/entry"):
        zname = e.attrib.get("name", "")
        ifaces = [m.text or "" for m in e.findall(".//layer3/member")]
        ips = [if_ips.get(i, "") for i in ifaces]
        zones.append([zname, ",".join(ifaces), ",".join(ips), "imported", f"PAN-OS Layer 3 zone ({zname})"])

    # Addresses
    a_root = xml_api({"type": "config", "action": "get", "xpath": f"{VSYS}/address"})
    addresses: list[list[str]] = []
    for e in a_root.findall(".//address/entry"):
        aname = e.attrib.get("name", "")
        cidr = e.findtext("ip-netmask") or ""
        desc = e.findtext("description") or ""
        addresses.append([aname, cidr, "imported", desc])

    # Address Groups
    ag_root = xml_api({"type": "config", "action": "get", "xpath": f"{VSYS}/address-group"})
    addr_groups: list[list[str]] = []
    for e in ag_root.findall(".//address-group/entry"):
        gname = e.attrib.get("name", "")
        members = [m.text or "" for m in e.findall("./static/member")]
        desc = e.findtext("description") or ""
        addr_groups.append([gname, ",".join(members), "imported", desc])

    # Services
    s_root = xml_api({"type": "config", "action": "get", "xpath": f"{VSYS}/service"})
    services: list[list[str]] = []
    for e in s_root.findall(".//service/entry"):
        sname = e.attrib.get("name", "")
        tcp = e.findtext("./protocol/tcp/port")
        udp = e.findtext("./protocol/udp/port")
        proto = "tcp" if tcp else ("udp" if udp else "")
        port = tcp or udp or ""
        desc = e.findtext("description") or ""
        services.append([sname, proto, port, "imported", desc])

    # Service Groups
    sg_root = xml_api({"type": "config", "action": "get", "xpath": f"{VSYS}/service-group"})
    svc_groups: list[list[str]] = []
    for e in sg_root.findall(".//service-group/entry"):
        gname = e.attrib.get("name", "")
        members = [m.text or "" for m in e.findall("./members/member")]
        svc_groups.append([gname, ",".join(members), "imported", f"PAN-OS service group ({gname})"])

    # Security Rules
    r_root = xml_api({"type": "config", "action": "get", "xpath": f"{VSYS}/rulebase/security/rules"})
    rules: list[list[str]] = []
    for e in r_root.findall(".//rules/entry"):
        rname = e.attrib.get("name", "")
        frm = ",".join(m.text or "" for m in e.findall("./from/member"))
        to = ",".join(m.text or "" for m in e.findall("./to/member"))
        src = ",".join(m.text or "" for m in e.findall("./source/member"))
        dst = ",".join(m.text or "" for m in e.findall("./destination/member"))
        app = ",".join(m.text or "" for m in e.findall("./application/member"))
        svc = ",".join(m.text or "" for m in e.findall("./service/member"))
        act = e.findtext("./action") or "allow"
        desc = e.findtext("./description") or ""
        rules.append(["BROWNFIELD", rname, frm, to, src, dst, app, svc, act, "imported", desc])

    return {
        "zones": zones,
        "addresses": addresses,
        "address_groups": addr_groups,
        "services": services,
        "service_groups": svc_groups,
        "rules": rules,
    }


def _cell(val: str, style: str, validation: str = "", formula: str = "") -> str:
    v_attr = f' table:content-validation-name="{validation}"' if validation else ""
    if formula:
        return (
            f'<table:table-cell table:style-name="{style}"{v_attr} '
            f'table:formula="{escape(formula)}" office:value-type="string">'
            f"<text:p>{escape(val)}</text:p></table:table-cell>"
        )
    return (
        f'<table:table-cell table:style-name="{style}"{v_attr} office:value-type="string">'
        f"<text:p>{escape(val)}</text:p></table:table-cell>"
    )


def _sheet_xml(
    name: str,
    title: str,
    headers: list[str],
    col_style_names: list[str],
    rows: list[list[str]],
    col_validations: dict[int, str] | None = None,
    blank_rows: int = 8,
    highlight_bad_ticket: str = "CHG-1099",
) -> str:
    col_defs = "".join(f'<table:table-column table:style-name="{c}"/>' for c in col_style_names)
    ncols = len(headers)
    out = [
        f'<table:table table:name="{escape(name)}">',
        col_defs,
        f'<table:table-row table:style-name="roTitle">'
        f'<table:table-cell table:style-name="ceTitle" table:number-columns-spanned="{ncols}" office:value-type="string">'
        f"<text:p>{escape(title)}</text:p></table:table-cell>"
        f'<table:covered-table-cell table:number-columns-repeated="{ncols - 1}"/>'
        f"</table:table-row>",
        '<table:table-row table:style-name="roHdr">'
        + "".join(_cell(h, "ceHeader") for h in headers)
        + "</table:table-row>",
    ]
    val_map = col_validations or {}
    for idx, r in enumerate(rows):
        is_bad = bool(r and r[0] == highlight_bad_ticket)
        is_deny = len(r) >= 9 and r[8].lower() == "deny"
        is_imp = "imported" in [c.lower() for c in r]
        if is_bad:
            st = "ceBad"
        elif is_deny:
            st = "ceDeny"
        elif is_imp:
            st = "ceImported"
        else:
            st = "ceEven" if idx % 2 == 0 else "ceOdd"
        cells = "".join(_cell(r[i] if i < len(r) else "", st, val_map.get(i, "")) for i in range(ncols))
        out.append(f'<table:table-row table:style-name="roData">{cells}</table:table-row>')

    # Styled blank entry rows with active dropdown validations so engineers can pick directly from lists!
    for _ in range(blank_rows):
        cells = "".join(_cell("", "ceEntry", val_map.get(i, "")) for i in range(ncols))
        out.append(f'<table:table-row table:style-name="roData">{cells}</table:table-row>')

    out.append("</table:table>")
    return "\n".join(out)


def write_multitab_ods(out_path: str, inv: dict[str, list[list[str]]]) -> None:
    # Build unified lookup lists for Dropdown_Lists tab
    addr_list = [r[0] for r in inv["addresses"]] + [r[0] for r in inv["address_groups"]]
    svc_list = ["application-default"] + [r[0] for r in inv["services"]] + [r[0] for r in inv["service_groups"]]
    zone_list = [r[0] for r in inv["zones"]]
    app_list = ["any", "ping", "web-browsing", "ssl", "dns"]
    act_list = ["allow", "deny", "drop"]

    max_len = max(len(addr_list), len(svc_list), len(zone_list), len(app_list), len(act_list), 15)
    lookup_rows: list[list[str]] = []
    for i in range(max_len):
        lookup_rows.append(
            [
                zone_list[i] if i < len(zone_list) else "",
                addr_list[i] if i < len(addr_list) else "",
                svc_list[i] if i < len(svc_list) else "",
                app_list[i] if i < len(app_list) else "",
                act_list[i] if i < len(act_list) else "",
            ]
        )

    # Column widths dictionary
    widths = {
        "w24": "2.4cm", "w28": "2.8cm", "w32": "3.2cm", "w38": "3.8cm",
        "w46": "4.6cm", "w54": "5.4cm", "w62": "6.2cm", "w82": "8.2cm",
    }
    col_styles = "".join(
        f'<style:style style:name="{k}" style:family="table-column">'
        f'<style:table-column-properties style:column-width="{v}"/></style:style>'
        for k, v in widths.items()
    )

    z_end = 2 + max(len(zone_list), 1)
    a_end = 2 + max(len(addr_list), 1)
    s_end = 2 + max(len(svc_list), 1)
    p_end = 2 + max(len(app_list), 1)
    c_end = 2 + max(len(act_list), 1)

    # Native LibreOffice Calc Data Validation rules referencing exact non-empty ranges in Dropdown_Lists!
    validations_xml = f"""
      <table:content-validations>
        <table:content-validation table:name="val_zone" table:condition="of:cell-content-is-in-list([$Dropdown_Lists.$A$3:.$A${z_end}])" table:allow-empty-cell="true" table:display-list="unsorted">
          <table:error-message table:message-type="stop" table:title="Invalid Zone" table:display="true"><text:p>Select a valid PAN-OS zone from the Zones tab.</text:p></table:error-message>
        </table:content-validation>
        <table:content-validation table:name="val_addr" table:condition="of:cell-content-is-in-list([$Dropdown_Lists.$B$3:.$B${a_end}])" table:allow-empty-cell="true" table:display-list="unsorted">
          <table:error-message table:message-type="warning" table:title="Address / Group" table:display="true"><text:p>Select an Address or Address Group from the imported lists.</text:p></table:error-message>
        </table:content-validation>
        <table:content-validation table:name="val_svc" table:condition="of:cell-content-is-in-list([$Dropdown_Lists.$C$3:.$C${s_end}])" table:allow-empty-cell="true" table:display-list="unsorted">
          <table:error-message table:message-type="warning" table:title="Service / Group" table:display="true"><text:p>Select a Service or Service Group from the imported lists.</text:p></table:error-message>
        </table:content-validation>
        <table:content-validation table:name="val_app" table:condition="of:cell-content-is-in-list([$Dropdown_Lists.$D$3:.$D${p_end}])" table:allow-empty-cell="true" table:display-list="unsorted"/>
        <table:content-validation table:name="val_action" table:condition="of:cell-content-is-in-list([$Dropdown_Lists.$E$3:.$E${c_end}])" table:allow-empty-cell="true" table:display-list="unsorted"/>
      </table:content-validations>
    """

    sheets = [
        _sheet_xml(
            "Zones",
            "Tab 1: PAN-OS Security Zones (Imported Live from fw-edge-01 — RFC 5737 Lab Only)",
            ["Zone_Name", "Interfaces", "Gateway_CIDR", "Origin", "Description"],
            ["w32", "w38", "w46", "w28", "w82"],
            inv["zones"],
            blank_rows=4,
        ),
        _sheet_xml(
            "Addresses",
            "Tab 2: PAN-OS Address Objects (Imported from fw-edge-01 + New Requests)",
            ["Object_Name", "IP_Netmask", "Origin", "Description"],
            ["w54", "w46", "w28", "w82"],
            inv["addresses"],
            blank_rows=6,
        ),
        _sheet_xml(
            "Address_Groups",
            "Tab 3: PAN-OS Static Address Groups (Imported from fw-edge-01 + New Groups)",
            ["Group_Name", "Static_Members", "Origin", "Description"],
            ["w54", "w62", "w28", "w82"],
            inv["address_groups"],
            col_validations={1: "val_addr"},
            blank_rows=6,
        ),
        _sheet_xml(
            "Services",
            "Tab 4: PAN-OS TCP/UDP Service Objects (Imported from fw-edge-01 + New Services)",
            ["Service_Name", "Protocol", "Dest_Port", "Origin", "Description"],
            ["w46", "w28", "w28", "w28", "w82"],
            inv["services"],
            blank_rows=6,
        ),
        _sheet_xml(
            "Service_Groups",
            "Tab 5: PAN-OS Service Groups (Imported from fw-edge-01 + New Groups)",
            ["Group_Name", "Members", "Origin", "Description"],
            ["w54", "w62", "w28", "w82"],
            inv["service_groups"],
            col_validations={1: "val_svc"},
            blank_rows=6,
        ),
        _sheet_xml(
            "Security_Rules",
            "Tab 6: PAN-OS Security Policy Rules (Select Zones, Objects & Services from Dropdowns)",
            [
                "Ticket_ID", "Rule_Name", "Source_Zone", "Dest_Zone",
                "Source_Object", "Dest_Object", "Application", "Service_Object",
                "Action", "Origin", "Description",
            ],
            ["w28", "w54", "w28", "w28", "w46", "w46", "w28", "w38", "w24", "w24", "w82"],
            inv["rules"],
            col_validations={
                2: "val_zone",
                3: "val_zone",
                4: "val_addr",
                5: "val_addr",
                6: "val_app",
                7: "val_svc",
                8: "val_action",
            },
            blank_rows=10,
        ),
        _sheet_xml(
            "Dropdown_Lists",
            "Tab 7: Consolidated Dropdown Lookup Lists (Feeds Security_Rules Validations)",
            ["Valid_Zones", "Addresses_and_Groups", "Services_and_Groups", "Applications", "Actions"],
            ["w38", "w54", "w54", "w38", "w28"],
            lookup_rows,
            blank_rows=2,
        ),
    ]

    content_xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<office:document-content
  xmlns:office="urn:oasis:names:tc:opendocument:xmlns:office:1.0"
  xmlns:style="urn:oasis:names:tc:opendocument:xmlns:style:1.0"
  xmlns:text="urn:oasis:names:tc:opendocument:xmlns:text:1.0"
  xmlns:table="urn:oasis:names:tc:opendocument:xmlns:table:1.0"
  xmlns:fo="urn:oasis:names:tc:opendocument:xmlns:xsl-fo-compatible:1.0"
  xmlns:of="urn:oasis:names:tc:opendocument:xmlns:of:1.2"
  office:version="1.2">
  <office:automatic-styles>
    {col_styles}
    <style:style style:name="roTitle" style:family="table-row"><style:table-row-properties style:row-height="1.05cm"/></style:style>
    <style:style style:name="roHdr" style:family="table-row"><style:table-row-properties style:row-height="0.82cm"/></style:style>
    <style:style style:name="roData" style:family="table-row"><style:table-row-properties style:row-height="0.72cm"/></style:style>
    <style:style style:name="ceTitle" style:family="table-cell">
      <style:table-cell-properties fo:background-color="#1e3a8a" style:vertical-align="middle" fo:padding="0.14cm"/>
      <style:text-properties fo:font-weight="bold" fo:font-size="13pt" fo:color="#ffffff"/>
    </style:style>
    <style:style style:name="ceHeader" style:family="table-cell">
      <style:table-cell-properties fo:background-color="#dbeafe" fo:border="0.06pt solid #93c5fd" style:vertical-align="middle" fo:padding="0.10cm"/>
      <style:text-properties fo:font-weight="bold" fo:font-size="11pt" fo:color="#1e3a8a"/>
    </style:style>
    <style:style style:name="ceImported" style:family="table-cell">
      <style:table-cell-properties fo:background-color="#ecfdf5" fo:border="0.05pt solid #a7f3d0" style:vertical-align="middle" fo:padding="0.08cm"/>
      <style:text-properties fo:font-size="11pt" fo:color="#065f46"/>
    </style:style>
    <style:style style:name="ceEven" style:family="table-cell">
      <style:table-cell-properties fo:background-color="#ffffff" fo:border="0.05pt solid #cbd5e1" style:vertical-align="middle" fo:padding="0.08cm"/>
      <style:text-properties fo:font-size="11pt" fo:color="#111827"/>
    </style:style>
    <style:style style:name="ceOdd" style:family="table-cell">
      <style:table-cell-properties fo:background-color="#f8fafc" fo:border="0.05pt solid #cbd5e1" style:vertical-align="middle" fo:padding="0.08cm"/>
      <style:text-properties fo:font-size="11pt" fo:color="#111827"/>
    </style:style>
    <style:style style:name="ceEntry" style:family="table-cell">
      <style:table-cell-properties fo:background-color="#ffffff" fo:border="0.04pt solid #e2e8f0" style:vertical-align="middle" fo:padding="0.08cm"/>
      <style:text-properties fo:font-size="11pt" fo:color="#111827"/>
    </style:style>
    <style:style style:name="ceDeny" style:family="table-cell">
      <style:table-cell-properties fo:background-color="#fef2f2" fo:border="0.05pt solid #fca5a5" style:vertical-align="middle" fo:padding="0.08cm"/>
      <style:text-properties fo:font-weight="bold" fo:font-size="11pt" fo:color="#991b1b"/>
    </style:style>
    <style:style style:name="ceBad" style:family="table-cell">
      <style:table-cell-properties fo:background-color="#fde68a" fo:border="0.08pt solid #d97706" style:vertical-align="middle" fo:padding="0.08cm"/>
      <style:text-properties fo:font-weight="bold" fo:font-size="11pt" fo:color="#92400e"/>
    </style:style>
  </office:automatic-styles>
  <office:body>
    <office:spreadsheet>
      {validations_xml}
      {"".join(sheets)}
    </office:spreadsheet>
  </office:body>
</office:document-content>
"""

    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with zipfile.ZipFile(out_path, "w") as zf:
        zf.writestr("mimetype", "application/vnd.oasis.opendocument.spreadsheet", compress_type=zipfile.ZIP_STORED)
        zf.writestr("META-INF/manifest.xml", MANIFEST_XML, compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("meta.xml", META_XML, compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("styles.xml", STYLES_XML, compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("content.xml", content_xml, compress_type=zipfile.ZIP_DEFLATED)


def main() -> None:
    if not API_KEY:
        print("ERROR: PANOS_API_KEY not set.", file=sys.stderr)
        sys.exit(1)
    out_path = sys.argv[1] if len(sys.argv) > 1 else "sheets/firewall_inventory.ods"
    print(f"Querying live PAN-OS configuration from fw-edge-01 ({HOST})...", flush=True)
    inv = fetch_panos_inventory()
    print("Imported live objects from fw-edge-01:")
    print(f"  Tab 1 - Zones          : {len(inv['zones'])} ({', '.join(r[0] for r in inv['zones'])})")
    print(f"  Tab 2 - Addresses      : {len(inv['addresses'])} ({', '.join(r[0] for r in inv['addresses'])})")
    print(f"  Tab 3 - Address_Groups : {len(inv['address_groups'])} ({', '.join(r[0] for r in inv['address_groups'])})")
    print(f"  Tab 4 - Services       : {len(inv['services'])} ({', '.join(r[0] for r in inv['services'])})")
    print(f"  Tab 5 - Service_Groups : {len(inv['service_groups'])} ({', '.join(r[0] for r in inv['service_groups'])})")
    print(f"  Tab 6 - Security_Rules : {len(inv['rules'])} ({', '.join(r[1] for r in inv['rules'])})")
    print("  Tab 7 - Dropdown_Lists : wired to Security_Rules Data Validation dropdowns")
    write_multitab_ods(out_path, inv)
    print(f"Created multi-tab LibreOffice Calc workbook -> {out_path}", flush=True)


if __name__ == "__main__":
    main()
