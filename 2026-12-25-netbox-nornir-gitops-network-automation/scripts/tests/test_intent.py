"""Offline Pytest pre-flight validation suite for NetBox intent & Jinja2 StrictUndefined rendering."""
import ipaddress
import sys
from pathlib import Path
import pytest
from jinja2 import UndefinedError

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from deploy_bgp import render_leaf_config


SAMPLE_INTENT = {
    "leaf-01": {
        "local_asn": 65101,
        "router_id": "10.50.255.21",
        "advertise_prefix": "10.50.101.0/24",
        "neighbors": [
            {"ip": "10.50.254.0", "remote_asn": 65001, "description": "SPINE-01"},
            {"ip": "10.50.254.2", "remote_asn": 65001, "description": "SPINE-02"},
        ],
    },
    "leaf-02": {
        "local_asn": 65102,
        "router_id": "10.50.255.22",
        "advertise_prefix": "10.50.102.0/24",
        "neighbors": [
            {"ip": "10.50.254.4", "remote_asn": 65001, "description": "SPINE-01"},
            {"ip": "10.50.254.6", "remote_asn": 65001, "description": "SPINE-02"},
        ],
    },
}


def test_private_asn_and_no_prefix_overlap():
    nets = []
    asns = set()
    for host, data in SAMPLE_INTENT.items():
        asn = data["local_asn"]
        assert 64512 <= asn <= 65534, f"{host}: ASN {asn} outside private 2-byte range"
        assert asn not in asns, f"Duplicate leaf ASN {asn}"
        asns.add(asn)
        net = ipaddress.ip_network(data["advertise_prefix"], strict=True)
        for existing in nets:
            assert not net.overlaps(existing), f"Prefix overlap: {net} vs {existing}"
        nets.append(net)


def test_deterministic_jinja_render():
    cfg = render_leaf_config("leaf-01", SAMPLE_INTENT["leaf-01"])
    assert "router bgp 65101" in cfg
    assert "router-id 10.50.255.21" in cfg
    assert "neighbor 10.50.254.0 remote-as 65001" in cfg


def test_strict_undefined_fails_on_missing_field():
    broken = {"local_asn": 65101, "advertise_prefix": "10.50.101.0/24", "neighbors": []}
    with pytest.raises(UndefinedError):
        render_leaf_config("leaf-broken", broken)
