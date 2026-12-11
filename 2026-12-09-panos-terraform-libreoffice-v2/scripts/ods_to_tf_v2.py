#!/usr/bin/env python3
"""Compile a multi-tab LibreOffice Calc (.ods) firewall workbook (Zones, Addresses,
Address_Groups, Services, Service_Groups, Security_Rules) into Terraform tfvars JSON
with cross-tab referential integrity and strict NetOps security guardrails.
"""
from __future__ import annotations

import ipaddress
import json
import os
import re
import sys
import zipfile
import xml.etree.ElementTree as ET

NS = {
    "table": "urn:oasis:names:tc:opendocument:xmlns:table:1.0",
    "text": "urn:oasis:names:tc:opendocument:xmlns:text:1.0",
}

ALLOWED_LAB_NETS = [
    ipaddress.ip_network("192.0.2.0/24"),
    ipaddress.ip_network("198.51.100.0/24"),
    ipaddress.ip_network("203.0.113.0/24"),
]
ALLOWED_ACTIONS = {"allow", "deny", "drop"}
NAME_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_-]{1,61}$")


def parse_multitab_ods(path: str) -> dict[str, list[dict[str, str]]]:
    with zipfile.ZipFile(path, "r") as zf:
        root = ET.fromstring(zf.read("content.xml"))

    sheets: dict[str, list[dict[str, str]]] = {}
    for tbl in root.findall(".//table:table", NS):
        tname = tbl.attrib.get(f"{{{NS['table']}}}name", "")
        raw_rows: list[list[str]] = []
        for row in tbl.findall("table:table-row", NS):
            cells: list[str] = []
            for cell in row.findall("table:table-cell", NS):
                rep = int(cell.attrib.get(f"{{{NS['table']}}}number-columns-repeated", "1"))
                txt = " ".join("".join(p.itertext()).strip() for p in cell.findall("text:p", NS)).strip()
                if rep > 20 and not txt:
                    continue
                cells.extend([txt] * rep)
            if any(c for c in cells):
                raw_rows.append(cells)

        # Row 0 is banner title, Row 1 is column header row
        if len(raw_rows) < 2:
            sheets[tname] = []
            continue
        headers = [h.strip() for h in raw_rows[1] if h.strip()]
        recs: list[dict[str, str]] = []
        for r in raw_rows[2:]:
            if len(r) < len(headers):
                r = r + [""] * (len(headers) - len(r))
            rec = {headers[i]: r[i].strip() for i in range(len(headers))}
            if any(v for v in rec.values()):
                recs.append(rec)
        sheets[tname] = recs
    return sheets


def main() -> None:
    if len(sys.argv) < 3:
        print("Usage: ods_to_tf_v2.py <input.ods> <output.auto.tfvars.json>", file=sys.stderr)
        sys.exit(2)

    ods_path, out_path = sys.argv[1], sys.argv[2]
    print(f"Reading multi-tab LibreOffice Calc workbook: {ods_path}")
    sheets = parse_multitab_ods(ods_path)

    for req in ("Zones", "Addresses", "Address_Groups", "Services", "Service_Groups", "Security_Rules"):
        if req not in sheets:
            print(f"ERROR: Required tab '{req}' missing from {ods_path}", file=sys.stderr)
            sys.exit(1)

    print(
        f"Parsed tabs -> Zones={len(sheets['Zones'])}, Addresses={len(sheets['Addresses'])}, "
        f"Address_Groups={len(sheets['Address_Groups'])}, Services={len(sheets['Services'])}, "
        f"Service_Groups={len(sheets['Service_Groups'])}, Security_Rules={len(sheets['Security_Rules'])}"
    )

    errors: list[str] = []
    valid_zones = {r["Zone_Name"].lower() for r in sheets["Zones"] if r.get("Zone_Name")}

    all_addresses: set[str] = set()
    new_addresses: dict[str, dict[str, str]] = {}
    for idx, r in enumerate(sheets["Addresses"], start=1):
        name, cidr, origin, desc = r.get("Object_Name", ""), r.get("IP_Netmask", ""), r.get("Origin", "new").lower(), r.get("Description", "")
        if not NAME_RE.match(name):
            errors.append(f"Addresses row {idx}: invalid Object_Name '{name}'")
            continue
        try:
            net = ipaddress.ip_network(cidr, strict=False)
            if not any(net.subnet_of(a) for a in ALLOWED_LAB_NETS):
                errors.append(f"Addresses row {idx} ({name}): CIDR '{cidr}' outside RFC 5737 lab ranges")
                continue
        except ValueError:
            errors.append(f"Addresses row {idx} ({name}): invalid CIDR '{cidr}'")
            continue
        all_addresses.add(name)
        if origin != "imported":
            new_addresses[name] = {"ip_netmask": str(net), "description": desc}

    all_addr_groups: set[str] = set()
    new_addr_groups: dict[str, dict] = {}
    for idx, r in enumerate(sheets["Address_Groups"], start=1):
        gname = r.get("Group_Name", "")
        members = [m.strip() for m in r.get("Static_Members", "").split(",") if m.strip()]
        origin = r.get("Origin", "new").lower()
        desc = r.get("Description", "")
        if not NAME_RE.match(gname):
            errors.append(f"Address_Groups row {idx}: invalid Group_Name '{gname}'")
            continue
        for m in members:
            if m not in all_addresses:
                errors.append(f"Address_Groups row {idx} ({gname}): member '{m}' not found in Addresses tab")
        all_addr_groups.add(gname)
        if origin != "imported":
            new_addr_groups[gname] = {"static": members, "description": desc}

    all_services: set[str] = set()
    new_services: dict[str, dict[str, str]] = {}
    for idx, r in enumerate(sheets["Services"], start=1):
        sname = r.get("Service_Name", "")
        proto = r.get("Protocol", "").lower()
        port = r.get("Dest_Port", "")
        origin = r.get("Origin", "new").lower()
        desc = r.get("Description", "")
        if not NAME_RE.match(sname):
            errors.append(f"Services row {idx}: invalid Service_Name '{sname}'")
            continue
        if proto not in ("tcp", "udp") or not port.isdigit() or not (1 <= int(port) <= 65535):
            errors.append(f"Services row {idx} ({sname}): invalid protocol/port '{proto}/{port}'")
            continue
        all_services.add(sname)
        if origin != "imported":
            new_services[sname] = {"protocol": proto, "port": port, "description": desc}

    all_svc_groups: set[str] = set()
    new_svc_groups: dict[str, dict] = {}
    for idx, r in enumerate(sheets["Service_Groups"], start=1):
        gname = r.get("Group_Name", "")
        members = [m.strip() for m in r.get("Members", "").split(",") if m.strip()]
        origin = r.get("Origin", "new").lower()
        if not NAME_RE.match(gname):
            errors.append(f"Service_Groups row {idx}: invalid Group_Name '{gname}'")
            continue
        for m in members:
            if m not in all_services:
                errors.append(f"Service_Groups row {idx} ({gname}): member '{m}' not found in Services tab")
        all_svc_groups.add(gname)
        if origin != "imported":
            new_svc_groups[gname] = {"members": members}

    valid_addr_refs = all_addresses | all_addr_groups
    valid_svc_refs = all_services | all_svc_groups | {"application-default"}

    seen_rules: set[str] = set()
    new_rules: list[dict] = []
    for idx, r in enumerate(sheets["Security_Rules"], start=1):
        ticket = r.get("Ticket_ID", "")
        rname = r.get("Rule_Name", "")
        src_z = r.get("Source_Zone", "").lower()
        dst_z = r.get("Dest_Zone", "").lower()
        src_objs = [x.strip() for x in r.get("Source_Object", "").split(",") if x.strip()]
        dst_objs = [x.strip() for x in r.get("Dest_Object", "").split(",") if x.strip()]
        apps = [x.strip() for x in r.get("Application", "any").split(",") if x.strip()]
        svcs = [x.strip() for x in r.get("Service_Object", "").split(",") if x.strip()]
        action = r.get("Action", "").lower()
        origin = r.get("Origin", "new").lower()
        desc = r.get("Description", "")

        prefix = f"Security_Rules row {idx} ({ticket or '?'} / {rname or '?'})"
        if not NAME_RE.match(rname):
            errors.append(f"{prefix}: invalid Rule_Name '{rname}'")
        if rname in seen_rules:
            errors.append(f"{prefix}: duplicate Rule_Name '{rname}'")
        seen_rules.add(rname)

        if src_z not in valid_zones or dst_z not in valid_zones:
            errors.append(f"{prefix}: unknown zone pair '{src_z}' -> '{dst_z}'")
        if action not in ALLOWED_ACTIONS:
            errors.append(f"{prefix}: invalid Action '{action}'")

        # NetOps security guardrails!
        if src_z == "untrust" and dst_z == "trust" and action == "allow":
            errors.append(
                f"{prefix}: GUARDRAIL BLOCKED — direct 'untrust -> trust' allow rule is prohibited; "
                f"inbound traffic must terminate in 'dmz'."
            )
        if action == "allow" and (
            any(x.lower() == "any" for x in src_objs)
            or any(x.lower() == "any" for x in dst_objs)
            or any(x.lower() == "any" for x in svcs)
        ):
            errors.append(
                f"{prefix}: GUARDRAIL BLOCKED — wildcard 'any' source, destination, or service "
                f"is forbidden on allow rules."
            )

        # Cross-tab referential integrity!
        for x in src_objs:
            if x.lower() != "any" and x not in valid_addr_refs:
                errors.append(f"{prefix}: Source_Object '{x}' not found in Addresses or Address_Groups tab")
        for x in dst_objs:
            if x.lower() != "any" and x not in valid_addr_refs:
                errors.append(f"{prefix}: Dest_Object '{x}' not found in Addresses or Address_Groups tab")
        for x in svcs:
            if x.lower() != "any" and x not in valid_svc_refs:
                errors.append(f"{prefix}: Service_Object '{x}' not found in Services or Service_Groups tab")

        if origin != "imported" and not errors:
            new_rules.append(
                {
                    "name": rname,
                    "source_zones": [src_z],
                    "destination_zones": [dst_z],
                    "source_addresses": src_objs,
                    "destination_addresses": dst_objs,
                    "applications": apps,
                    "services": svcs,
                    "action": action,
                    "description": f"[{ticket}] {desc}",
                }
            )

    if errors:
        print("\nPOLICY VALIDATION FAILED — Terraform generation aborted:")
        for e in errors:
            print(f"  [REJECTED] {e}")
        sys.exit(1)

    payload = {
        "spreadsheet_addresses": new_addresses,
        "spreadsheet_address_groups": new_addr_groups,
        "spreadsheet_services": new_services,
        "spreadsheet_service_groups": new_svc_groups,
        "spreadsheet_rules": new_rules,
    }
    os.makedirs(os.path.dirname(os.path.abspath(out_path)), exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
        f.write("\n")

    print("\nValidation passed (0 violations, 100% cross-tab object integrity).")
    print(f"  New address objects : {len(new_addresses)}")
    print(f"  New address groups  : {len(new_addr_groups)}")
    print(f"  New service objects : {len(new_services)}")
    print(f"  New service groups  : {len(new_svc_groups)}")
    print(f"  New security rules  : {len(new_rules)}")
    print(f"Wrote Terraform inputs -> {out_path}")


if __name__ == "__main__":
    main()
