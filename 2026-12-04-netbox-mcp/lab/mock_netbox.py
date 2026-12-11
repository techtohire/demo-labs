#!/usr/bin/env python3
"""Faithful local MOCK of the NetBox REST API (read-only subset).

This is NOT NetBox. It is a stand-in that serves the same REST shapes the
netbox-mcp-server calls (paginated list, object-by-id, q= search,
/available-prefixes/, core/object-changes/). Data is 100% synthetic and uses
only RFC5737 documentation IP ranges. Loopback-only (127.0.0.1)."""
import json, re, ipaddress
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

# ---------- synthetic dataset (RFC5737 docs ranges only) ----------
SITE = {"id": 1, "url": "/api/dcim/sites/1/", "display": "LAB-DC1", "name": "LAB-DC1",
        "slug": "lab-dc1", "status": {"value": "active", "label": "Active"}}
def sref(): return {"id": 1, "url": "/api/dcim/sites/1/", "display": "LAB-DC1", "name": "LAB-DC1", "slug": "lab-dc1"}
ROLE_R = {"id": 1, "name": "Router", "slug": "router", "display": "Router"}
ROLE_S = {"id": 2, "name": "Access Switch", "slug": "access-switch", "display": "Access Switch"}
MANUF  = {"id": 1, "name": "Lab Vendor", "slug": "lab-vendor", "display": "Lab Vendor"}
DTYPE  = {"id": 1, "display": "LabOS-1000", "manufacturer": MANUF, "model": "LabOS-1000", "slug": "labos-1000"}

def vlan(i): 
    m = {v["id"]: v for v in VLANS}
    return {"id": i, "url": f"/api/ipam/vlans/{i}/", "display": m[i]["display"], "vid": m[i]["vid"], "name": m[i]["name"]}
VLANS = [
    {"id": 10, "url": "/api/ipam/vlans/10/", "display": "10 (MGMT)",  "vid": 10, "name": "MGMT",   "site": sref(), "status": {"value":"active","label":"Active"}},
    {"id": 20, "url": "/api/ipam/vlans/20/", "display": "20 (USERS)", "vid": 20, "name": "USERS",  "site": sref(), "status": {"value":"active","label":"Active"}},
    {"id": 30, "url": "/api/ipam/vlans/30/", "display": "30 (VOICE)", "vid": 30, "name": "VOICE",  "site": sref(), "status": {"value":"active","label":"Active"}},
    {"id": 99, "url": "/api/ipam/vlans/99/", "display": "99 (NATIVE)","vid": 99, "name": "NATIVE", "site": sref(), "status": {"value":"active","label":"Active"}},
]

def dev(i, name, role):
    return {"id": i, "url": f"/api/dcim/devices/{i}/", "display": name, "name": name,
            "device_type": DTYPE, "role": role, "device_role": role, "site": sref(),
            "status": {"value":"active","label":"Active"}, "primary_ip4": None}
DEVICES = [
    dev(1, "router1", ROLE_R), dev(2, "router2", ROLE_R),
    dev(3, "switch1", ROLE_S), dev(4, "switch2", ROLE_S),
]
def dref(i):
    d = {x["id"]: x for x in DEVICES}[i]
    return {"id": i, "url": d["url"], "display": d["name"], "name": d["name"]}

# interface: enabled, cable (id|None), mark_connected, count_ipaddresses, untagged_vlan
_IF = []
_ifid = 0
def addif(device_id, name, *, enabled=True, cable=None, mark_connected=False,
          untagged_vlan=None, iftype=("1000base-t","1000BASE-T (1GE)"), desc=""):
    global _ifid; _ifid += 1
    _IF.append({
        "id": _ifid, "url": f"/api/dcim/interfaces/{_ifid}/",
        "display": f"{dref(device_id)['name']} {name}", "device": dref(device_id),
        "name": name, "enabled": enabled, "description": desc,
        "type": {"value": iftype[0], "label": iftype[1]},
        "cable": ({"id": cable} if cable else None),
        "mark_connected": mark_connected,
        "untagged_vlan": (vlan(untagged_vlan) if untagged_vlan else None),
        "count_ipaddresses": 0,  # patched after IPs assigned
    })
    return _ifid

# router1: two uplinks (cabled, with IPs), one spare (down/unused), loopback
r1_up1 = addif(1, "GigabitEthernet0/0", cable=1, mark_connected=True, desc="UPLINK to router2")
r1_up2 = addif(1, "GigabitEthernet0/1", cable=2, mark_connected=True, desc="UPLINK to switch1")
r1_sp  = addif(1, "GigabitEthernet0/2", enabled=False, desc="")  # unused
r1_lo  = addif(1, "Loopback0", desc="Router ID")
# router2: one uplink (cabled, IP), one spare unused, loopback
r2_up1 = addif(2, "GigabitEthernet0/0", cable=1, mark_connected=True, desc="UPLINK to router1")
r2_sp  = addif(2, "GigabitEthernet0/1", enabled=False, desc="")   # unused
r2_lo  = addif(2, "Loopback0", desc="Router ID")
# switch1: uplink to router1, two access ports in VLAN 20 (one used one free), one spare
s1_up  = addif(3, "GigabitEthernet1/0/1", cable=2, mark_connected=True, desc="UPLINK to router1")
s1_a1  = addif(3, "GigabitEthernet1/0/2", cable=3, mark_connected=True, untagged_vlan=20, desc="Access USERS")
s1_a2  = addif(3, "GigabitEthernet1/0/3", untagged_vlan=20, desc="Access USERS (patched, no device)")  # unused (no cable)
s1_sp  = addif(3, "GigabitEthernet1/0/4", enabled=False, desc="")  # unused
# switch2: everything spare/unused
s2_a1  = addif(4, "GigabitEthernet1/0/1", untagged_vlan=30, desc="")  # unused
s2_a2  = addif(4, "GigabitEthernet1/0/2", enabled=False, desc="")     # unused

INTERFACES = _IF

def ifref(i):
    x = {y["id"]: y for y in INTERFACES}[i]
    return {"id": i, "url": x["url"], "display": x["display"], "name": x["name"],
            "device": x["device"]}

_IP = []
_ipid = 0
def addip(addr, iface_id):
    global _ipid; _ipid += 1
    _IP.append({
        "id": _ipid, "url": f"/api/ipam/ip-addresses/{_ipid}/", "display": addr,
        "address": addr, "family": {"value": 4, "label": "IPv4"},
        "status": {"value":"active","label":"Active"},
        "assigned_object_type": "dcim.interface",
        "assigned_object_id": iface_id,
        "assigned_object": ifref(iface_id),
    })
    # bump interface ip count
    for it in INTERFACES:
        if it["id"] == iface_id: it["count_ipaddresses"] += 1
    return _ipid

addip("192.0.2.1/30", r1_up1)   # router1 Gi0/0 uplink
addip("192.0.2.5/30", r1_up2)   # router1 Gi0/1 uplink
addip("198.51.100.1/32", r1_lo) # router1 loopback
addip("192.0.2.2/30", r2_up1)   # router2 Gi0/0
addip("198.51.100.2/32", r2_lo) # router2 loopback
addip("192.0.2.6/30", s1_up)    # switch1 uplink
addip("203.0.113.10/24", s1_a1) # switch1 access host (VLAN 20)

IPS = _IP

PREFIXES = [
    {"id": 1, "url": "/api/ipam/prefixes/1/", "display": "192.0.2.0/30", "prefix": "192.0.2.0/30", "family": {"value":4,"label":"IPv4"}, "site": sref(), "vlan": None, "vrf": None, "status": {"value":"active","label":"Active"}, "description": "P2P router1<->router2"},
    {"id": 2, "url": "/api/ipam/prefixes/2/", "display": "192.0.2.4/30", "prefix": "192.0.2.4/30", "family": {"value":4,"label":"IPv4"}, "site": sref(), "vlan": None, "vrf": None, "status": {"value":"active","label":"Active"}, "description": "P2P router1<->switch1"},
    {"id": 3, "url": "/api/ipam/prefixes/3/", "display": "198.51.100.0/24", "prefix": "198.51.100.0/24", "family": {"value":4,"label":"IPv4"}, "site": sref(), "vlan": None, "vrf": None, "status": {"value":"active","label":"Active"}, "description": "Loopbacks"},
    {"id": 4, "url": "/api/ipam/prefixes/4/", "display": "203.0.113.0/24", "prefix": "203.0.113.0/24", "family": {"value":4,"label":"IPv4"}, "site": sref(), "vlan": vlan(20), "vrf": None, "status": {"value":"active","label":"Active"}, "description": "USERS access subnet"},
    {"id": 5, "url": "/api/ipam/prefixes/5/", "display": "203.0.113.128/25", "prefix": "203.0.113.128/25", "family": {"value":4,"label":"IPv4"}, "site": sref(), "vlan": None, "vrf": None, "status": {"value":"reserved","label":"Reserved"}, "description": "Reserved growth (no VLAN)"},
]

CIRCUITS = [
    {"id": 1, "url": "/api/circuits/circuits/1/", "display": "LAB-CKT-001", "cid": "LAB-CKT-001",
     "provider": {"id":1,"name":"Lab Transit","slug":"lab-transit","display":"Lab Transit"},
     "type": {"id":1,"name":"Internet","slug":"internet","display":"Internet"},
     "status": {"value":"active","label":"Active"},
     "termination_a": {"site": sref()}, "description": "Lab internet circuit"},
]

CHANGES = []  # read-only lab, no change history

# endpoint path -> list
TABLES = {
    "dcim/sites": [SITE],
    "dcim/devices": DEVICES,
    "dcim/interfaces": INTERFACES,
    "dcim/device-roles": [ROLE_R, ROLE_S],
    "ipam/vlans": VLANS,
    "ipam/ip-addresses": IPS,
    "ipam/prefixes": PREFIXES,
    "circuits/circuits": CIRCUITS,
    "core/object-changes": CHANGES,
    "extras/object-changes": CHANGES,
}

def _get_field(obj, key):
    return obj.get(key)

def _matches(obj, key, val):
    """Faithful-ish NetBox filter semantics for the fields this lab uses."""
    # NetBox __empty lookup (e.g. vlan_id__empty=true -> field is null/absent)
    if key.endswith("__empty"):
        base = key[:-7]
        want_empty = str(val).lower() in ("true", "1")
        fk = {"vlan_id": "vlan", "vlan": "vlan", "vrf_id": "vrf", "vrf": "vrf",
              "site_id": "site", "site": "site", "untagged_vlan_id": "untagged_vlan"}.get(base, base)
        cur = obj.get(fk)
        is_empty = cur in (None, "", [], {})
        return is_empty == want_empty
    # null handling
    nullish = val in ("null", "")
    def nested_id(field):
        v = obj.get(field)
        if isinstance(v, dict): return v.get("id")
        return None
    def nested_name(field):
        v = obj.get(field)
        if isinstance(v, dict): return (v.get("name") or v.get("slug"))
        return None
    # ip-addresses: filter by device / device_id via assigned interface's device (checked first)
    if key in ("device", "device_id") and "assigned_object" in obj:
        ao = obj.get("assigned_object") or {}
        dv = ao.get("device") or {}
        if nullish: return not dv
        if key.endswith("_id"): return str(dv.get("id")) == str(val)
        return str(dv.get("name","")).lower() == str(val).lower()
    # common foreign-key filters: <fk> (by slug/name) and <fk>_id (by id)
    fk_map = {
        "site": "site", "site_id": "site",
        "device": "device", "device_id": "device",
        "role": "role", "role_id": "role", "device_role": "role", "device_role_id": "role",
        "vlan": "vlan", "vlan_id": "vlan",
        "untagged_vlan_id": "untagged_vlan", "untagged_vlan": "untagged_vlan",
        "vrf": "vrf", "vrf_id": "vrf",
        "interface": "interface", "interface_id": "assigned_interface",
        "provider": "provider", "provider_id": "provider",
    }
    if key in fk_map:
        field = fk_map[key]
        # special: ip-address assigned to interface
        if field == "assigned_interface":
            if nullish: return obj.get("assigned_object_id") in (None,)
            try: return str(obj.get("assigned_object_id")) == str(val)
            except: return False
        if key.endswith("_id"):
            cur = nested_id(field)
            if nullish: return cur is None
            try: return str(cur) == str(val)
            except: return False
        else:
            cur = nested_name(field)
            if nullish: return cur is None
            return str(cur).lower() == str(val).lower() or (nested_id(field) is not None and str(nested_id(field)) == str(val))
    # scalar fields
    if key in ("name", "prefix", "cid", "address", "slug"):
        return str(obj.get(key, "")).lower() == str(val).lower()
    if key == "vid":
        try: return str(obj.get("vid")) == str(val)
        except: return False
    if key in ("enabled", "mark_connected"):
        return str(obj.get(key)).lower() == str(val).lower()
    if key == "cabled":
        has = obj.get("cable") is not None
        return has == (str(val).lower() == "true")
    # ip-addresses: filter by device / device_id via assigned interface's device
    if key in ("device", "device_id") and "assigned_object" in obj:
        ao = obj.get("assigned_object") or {}
        dv = ao.get("device") or {}
        if key.endswith("_id"): return str(dv.get("id")) == str(val)
        return str(dv.get("name","")).lower() == str(val).lower()
    # unknown filter -> ignore (don't exclude). NetBox would 400, but be lenient.
    return True

def _q_match(obj, q):
    q = q.lower()
    for f in ("name", "display", "address", "prefix", "cid", "description"):
        if q in str(obj.get(f, "")).lower(): return True
    return False

class H(BaseHTTPRequestHandler):
    def log_message(self, *a): 
        import sys
        sys.stderr.write("MOCK " + (a[0] % a[1:]) + "\n")
    def _send(self, code, obj):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
    def do_GET(self):
        u = urlparse(self.path)
        path = u.path.strip("/")
        qs = {k: v[0] for k, v in parse_qs(u.query).items()}
        # /api/status/  (NetBox version probe)
        if path in ("api/status", "api"):
            return self._send(200, {"netbox-version": "4.2.0 (lab-mock)", "python-version": "3.12"})
        m = re.match(r"^api/(.+?)/?$", path)
        if not m: return self._send(404, {"detail": "Not found."})
        rest = m.group(1)
        # available-prefixes
        ap = re.match(r"^(ipam/prefixes)/(\d+)/available-prefixes$", rest)
        if ap:
            pid = int(ap.group(2))
            parent = next((p for p in PREFIXES if p["id"] == pid), None)
            if not parent: return self._send(404, {"detail": "Not found."})
            net = ipaddress.ip_network(parent["prefix"], strict=False)
            children = [ipaddress.ip_network(p["prefix"]) for p in PREFIXES
                        if p["id"] != pid and ipaddress.ip_network(p["prefix"]).subnet_of(net)]
            free = [net]
            for c in children:
                nf = []
                for b in free:
                    if c.subnet_of(b):
                        nf.extend(b.address_exclude(c))
                    else:
                        nf.append(b)
                free = nf
            free = sorted(set(free), key=lambda n: (int(n.network_address), n.prefixlen))
            return self._send(200, [{"family": 4, "prefix": str(b), "vrf": None} for b in free])
        # object by id
        oid = re.match(r"^(.+)/(\d+)$", rest)
        if oid and oid.group(1) in TABLES:
            tbl = TABLES[oid.group(1)]; i = int(oid.group(2))
            obj = next((o for o in tbl if o["id"] == i), None)
            if obj is None: return self._send(404, {"detail": "Not found."})
            return self._send(200, obj)
        # list
        if rest in TABLES:
            rows = TABLES[rest]
            q = qs.pop("q", None)
            limit = int(qs.pop("limit", "50") or 50)
            offset = int(qs.pop("offset", "0") or 0)
            qs.pop("fields", None); qs.pop("brief", None); qs.pop("ordering", None)
            out = rows
            if q is not None:
                out = [o for o in out if _q_match(o, q)]
            for k, v in qs.items():
                out = [o for o in out if _matches(o, k, v)]
            count = len(out)
            page = out[offset:offset+limit]
            return self._send(200, {"count": count, "next": None, "previous": None, "results": page})
        return self._send(404, {"detail": "Not found."})

if __name__ == "__main__":
    import sys
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8080
    srv = ThreadingHTTPServer(("127.0.0.1", port), H)
    sys.stderr.write(f"mock netbox on 127.0.0.1:{port}\n")
    srv.serve_forever()
