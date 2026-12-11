"""Synthetic NetBox lab dataset. Documentation IPs only (RFC5737:
192.0.2.0/24, 198.51.100.0/24, 203.0.113.0/24). No real/third-party hosts."""

SITE = {"id": 1, "url": "/api/dcim/sites/1/", "display": "LAB-DC1",
        "name": "LAB-DC1", "slug": "lab-dc1", "status": {"value": "active", "label": "Active"}}

ROLES = {
    "router": {"id": 1, "name": "Router", "slug": "router", "display": "Router"},
    "switch": {"id": 2, "name": "Access Switch", "slug": "access-switch", "display": "Access Switch"},
}
MANUF = {"id": 1, "name": "Lab Vendor", "slug": "lab-vendor", "display": "Lab Vendor"}
DTYPE = {"id": 1, "display": "LabOS-1000", "manufacturer": MANUF, "model": "LabOS-1000", "slug": "labos-1000"}

VLANS = [
    {"id": 10, "url": "/api/ipam/vlans/10/", "display": "10 (MGMT)", "vid": 10, "name": "MGMT",   "site": _s(), "status": {"value": "active", "label": "Active"}},
    {"id": 20, "url": "/api/ipam/vlans/20/", "display": "20 (USERS)", "vid": 20, "name": "USERS",  "site": _s(), "status": {"value": "active", "label": "Active"}},
    {"id": 30, "url": "/api/ipam/vlans/30/", "display": "30 (VOICE)", "vid": 30, "name": "VOICE",  "site": _s(), "status": {"value": "active", "label": "Active"}},
    {"id": 99, "url": "/api/ipam/vlans/99/", "display": "99 (NATIVE)","vid": 99, "name": "NATIVE", "site": _s(), "status": {"value": "active", "label": "Active"}},
]
