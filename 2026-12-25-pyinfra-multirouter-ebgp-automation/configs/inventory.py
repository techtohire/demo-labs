# PyInfra Multi-Router 3-AS eBGP Inventory (configs/inventory.py)
# All three FRR routers are managed over isolated OOB SSH subnet 10.140.99.0/24.

ebgp_routers = [
    (
        "10.140.99.11",
        {
            "router_name": "AS65401-Edge",
            "asn": 65401,
            "router_id": "10.140.1.1",
            "loopback_cidr": "10.140.1.1/32",
            "lan_cidr": "172.16.141.1/24",
            "lan_network": "172.16.141.0/24",
            "links": [
                {"iface": "eth0", "cidr": "10.140.12.1/30", "desc": "eBGP Transit to AS65402-Core"},
                {"iface": "eth2", "cidr": "172.16.141.1/24", "desc": "Edge LAN Segment"},
            ],
            "neighbors": [
                {"ip": "10.140.12.2", "remote_as": 65402, "desc": "AS65402-Core"},
            ],
            "advertised": ["10.140.1.1/32", "172.16.141.0/24"],
        },
    ),
    (
        "10.140.99.12",
        {
            "router_name": "AS65402-Core",
            "asn": 65402,
            "router_id": "10.140.2.2",
            "loopback_cidr": "10.140.2.2/32",
            "lan_cidr": None,
            "lan_network": None,
            "links": [
                {"iface": "eth0", "cidr": "10.140.12.2/30", "desc": "eBGP Transit to AS65401-Edge"},
                {"iface": "eth2", "cidr": "10.140.23.1/30", "desc": "eBGP Transit to AS65403-Branch"},
            ],
            "neighbors": [
                {"ip": "10.140.12.1", "remote_as": 65401, "desc": "AS65401-Edge"},
                {"ip": "10.140.23.2", "remote_as": 65403, "desc": "AS65403-Branch"},
            ],
            "advertised": ["10.140.2.2/32"],
        },
    ),
    (
        "10.140.99.13",
        {
            "router_name": "AS65403-Branch",
            "asn": 65403,
            "router_id": "10.140.3.3",
            "loopback_cidr": "10.140.3.3/32",
            "lan_cidr": "172.16.143.1/24",
            "lan_network": "172.16.143.0/24",
            "links": [
                {"iface": "eth0", "cidr": "10.140.23.2/30", "desc": "eBGP Transit to AS65402-Core"},
                {"iface": "eth2", "cidr": "172.16.143.1/24", "desc": "Branch LAN Segment"},
            ],
            "neighbors": [
                {"ip": "10.140.23.1", "remote_as": 65402, "desc": "AS65402-Core"},
            ],
            "advertised": ["10.140.3.3/32", "172.16.143.0/24"],
        },
    ),
]
