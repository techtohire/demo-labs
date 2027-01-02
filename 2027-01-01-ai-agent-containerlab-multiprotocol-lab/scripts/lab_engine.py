#!/usr/bin/env python3
"""
Multi-Protocol Containerlab Engine (20 containers: Nokia SR Linux + FRR + Cisco IOL XE + Alpine).
Used by ai_net_agent.py to render topology.clab.yml from an AI-authored design plan,
deploy blank containers, and push every device configuration live over native CLIs.
"""
import json
import os
import subprocess
import time
from pathlib import Path

DEFAULT_PLAN = {
    "lab_name": "ai-multiprotocol-lab",
    "sites": {
        "site_a_dc": {
            "asn": 65100,
            "underlay": "OSPFv2 Area 0 (point-to-point)",
            "overlay": "iBGP EVPN (Spines = Route Reflectors) + VXLAN",
            "nos": "Nokia SR Linux v26.7.2 (ghcr.io/nokia/srlinux:latest)",
            "nodes": {
                "spine1": {"role": "spine-rr", "loopback": "10.255.1.1/32"},
                "spine2": {"role": "spine-rr", "loopback": "10.255.1.2/32"},
                "leaf1":  {"role": "leaf-vtep", "loopback": "10.255.1.11/32"},
                "leaf2":  {"role": "leaf-vtep", "loopback": "10.255.1.12/32"},
                "leaf3":  {"role": "leaf-vtep", "loopback": "10.255.1.13/32"},
                "leaf4":  {"role": "border-leaf", "loopback": "10.255.1.14/32"},
            },
        },
        "wan_core": {
            "asn": 65200,
            "protocol": "eBGP/iBGP IPv4 Unicast",
            "nos": "FRRouting 10.3.1 (quay.io/frrouting/frr:10.3.1)",
            "nodes": {
                "wan-r1": {"role": "wan-primary", "loopback": "10.255.2.1/32"},
                "wan-r2": {"role": "wan-backup",  "loopback": "10.255.2.2/32"},
            },
        },
        "site_b_branch": {
            "asn": 65300,
            "protocol": "eBGP dual-homed to WAN",
            "nos": "FRRouting 10.3.1 (quay.io/frrouting/frr:10.3.1)",
            "nodes": {
                "br-r1": {"role": "branch-edge", "loopback": "10.255.3.1/32", "lan": "10.60.0.1/24"},
            },
        },
        "lisp_mobility": {
            "nos": "Cisco IOL XE 17.18.02 (iol-xe-clab:17-18-02)",
            "eid_prefix": "10.50.0.0/24",
            "anycast_gw": "10.50.0.1/24",
            "auth_key": "lablispkey",
            "nodes": {
                "lisp-msmr":  {"role": "map-server-resolver", "asn": 65250, "rloc": "10.255.0.10/32"},
                "xtr-site-a": {"role": "site-a-xtr-pxtr",     "asn": 65150, "rloc": "10.255.0.11/32"},
                "xtr-site-b": {"role": "site-b-xtr-pxtr",     "asn": 65350, "rloc": "10.255.0.12/32"},
            },
        },
    },
    "tenants": {
        "vrf-t1": {
            "l3_vni": 10100,
            "rt": "target:65100:10100",
            "wan_connected": True,
            "subnets": [
                {"name": "mac-t1-net1", "l2_vni": 10010, "cidr": "10.10.1.0/24", "gw": "10.10.1.1/24", "leaves": ["leaf1", "leaf2"]},
                {"name": "mac-t1-net2", "l2_vni": 10012, "cidr": "10.10.2.0/24", "gw": "10.10.2.1/24", "leaves": ["leaf3"]},
            ],
        },
        "vrf-t2": {
            "l3_vni": 20200,
            "rt": "target:65100:20200",
            "wan_connected": False,
            "subnets": [
                {"name": "mac-t2-net1", "l2_vni": 20020, "cidr": "10.20.1.0/24", "gw": "10.20.1.1/24", "leaves": ["leaf1"]},
                {"name": "mac-t2-net2", "l2_vni": 20022, "cidr": "10.20.2.0/24", "gw": "10.20.2.1/24", "leaves": ["leaf3"]},
            ],
        },
    },
    "hosts": {
        "t1-h1":  {"ip": "10.10.1.10/24", "gw": "10.10.1.1", "segment": "Site A Tenant 1 (leaf1 L2 VNI 10010)"},
        "t1-h2":  {"ip": "10.10.1.20/24", "gw": "10.10.1.1", "segment": "Site A Tenant 1 (leaf2 L2 VNI 10010)"},
        "t1-app": {"ip": "10.10.2.10/24", "gw": "10.10.2.1", "segment": "Site A Tenant 1 (leaf3 L3 VNI 10100)"},
        "t2-h1":  {"ip": "10.20.1.10/24", "gw": "10.20.1.1", "segment": "Site A Tenant 2 (leaf1 VRF-T2)"},
        "t2-h2":  {"ip": "10.20.2.10/24", "gw": "10.20.2.1", "segment": "Site A Tenant 2 (leaf3 VRF-T2)"},
        "lisp-a": {"ip": "10.50.0.10/24", "gw": "10.50.0.1", "segment": "Site A LISP Mobile EID (xtr-site-a)"},
        "lisp-b": {"ip": "10.50.0.20/24", "gw": "10.50.0.1", "segment": "Site B LISP Mobile EID (xtr-site-b)"},
        "br-h1":  {"ip": "10.60.0.10/24", "gw": "10.60.0.1", "segment": "Site B Branch LAN (br-r1)"},
    },
}

TOPOLOGY_YAML = """name: ai-multiprotocol-lab
topology:
  nodes:
    # --- Site A Data Center Fabric: 2 Spines + 4 Leaves (Nokia SR Linux v26.7.2) ---
    spine1:
      kind: nokia_srlinux
      image: ghcr.io/nokia/srlinux:latest
    spine2:
      kind: nokia_srlinux
      image: ghcr.io/nokia/srlinux:latest
    leaf1:
      kind: nokia_srlinux
      image: ghcr.io/nokia/srlinux:latest
    leaf2:
      kind: nokia_srlinux
      image: ghcr.io/nokia/srlinux:latest
    leaf3:
      kind: nokia_srlinux
      image: ghcr.io/nokia/srlinux:latest
    leaf4:
      kind: nokia_srlinux
      image: ghcr.io/nokia/srlinux:latest

    # --- Redundant BGP WAN Core & Site B Branch (FRRouting 10.3.1, blank config, bgpd daemon ready) ---
    wan-r1:
      kind: linux
      image: quay.io/frrouting/frr:10.3.1
      cmd: sh -c "sed -i 's/bgpd=no/bgpd=yes/' /etc/frr/daemons && touch /etc/frr/vtysh.conf && chown frr:frr /etc/frr/vtysh.conf && exec /usr/lib/frr/docker-start"
    wan-r2:
      kind: linux
      image: quay.io/frrouting/frr:10.3.1
      cmd: sh -c "sed -i 's/bgpd=no/bgpd=yes/' /etc/frr/daemons && touch /etc/frr/vtysh.conf && chown frr:frr /etc/frr/vtysh.conf && exec /usr/lib/frr/docker-start"
    br-r1:
      kind: linux
      image: quay.io/frrouting/frr:10.3.1
      cmd: sh -c "sed -i 's/bgpd=no/bgpd=yes/' /etc/frr/daemons && touch /etc/frr/vtysh.conf && chown frr:frr /etc/frr/vtysh.conf && exec /usr/lib/frr/docker-start"

    # --- LISP Control Plane & Site xTRs (Cisco IOL XE 17.18.02) ---
    lisp-msmr:
      kind: linux
      image: iol-xe-clab:17-18-02
      env:
        IOL_HOSTNAME: LISP-MSMR
        IOL_APP_ID: "101"
    xtr-site-a:
      kind: linux
      image: iol-xe-clab:17-18-02
      env:
        IOL_HOSTNAME: XTR-SITE-A
        IOL_APP_ID: "102"
    xtr-site-b:
      kind: linux
      image: iol-xe-clab:17-18-02
      env:
        IOL_HOSTNAME: XTR-SITE-B
        IOL_APP_ID: "103"

    # --- Test Hosts in Every Segment (8 x Alpine Linux) ---
    t1-h1:
      kind: linux
      image: alpine:latest
    t1-h2:
      kind: linux
      image: alpine:latest
    t1-app:
      kind: linux
      image: alpine:latest
    t2-h1:
      kind: linux
      image: alpine:latest
    t2-h2:
      kind: linux
      image: alpine:latest
    lisp-a:
      kind: linux
      image: alpine:latest
    lisp-b:
      kind: linux
      image: alpine:latest
    br-h1:
      kind: linux
      image: alpine:latest

  links:
    # Site A Spine-Leaf Full Mesh (OSPF Underlay)
    - endpoints: ["spine1:e1-1", "leaf1:e1-1"]
    - endpoints: ["spine1:e1-2", "leaf2:e1-1"]
    - endpoints: ["spine1:e1-3", "leaf3:e1-1"]
    - endpoints: ["spine1:e1-4", "leaf4:e1-1"]
    - endpoints: ["spine2:e1-1", "leaf1:e1-2"]
    - endpoints: ["spine2:e1-2", "leaf2:e1-2"]
    - endpoints: ["spine2:e1-3", "leaf3:e1-2"]
    - endpoints: ["spine2:e1-4", "leaf4:e1-2"]

    # Site A DC Tenant Hosts -> Leaves
    - endpoints: ["leaf1:e1-3", "t1-h1:eth1"]
    - endpoints: ["leaf1:e1-4", "t2-h1:eth1"]
    - endpoints: ["leaf2:e1-3", "t1-h2:eth1"]
    - endpoints: ["leaf3:e1-3", "t1-app:eth1"]
    - endpoints: ["leaf3:e1-4", "t2-h2:eth1"]

    # Site A Border Leaf4 (VRF-T1) -> Redundant BGP WAN
    - endpoints: ["leaf4:e1-3", "wan-r1:eth1"]
    - endpoints: ["leaf4:e1-4", "wan-r2:eth1"]

    # BGP WAN Core & Dual-Homed Site B Branch
    - endpoints: ["wan-r1:eth2", "br-r1:eth1"]
    - endpoints: ["wan-r2:eth2", "br-r1:eth2"]
    - endpoints: ["wan-r1:eth3", "wan-r2:eth3"]
    - endpoints: ["br-r1:eth3",  "br-h1:eth1"]

    # LISP Control Plane (MS/MR) & Site xTRs over BGP WAN
    - endpoints: ["wan-r1:eth4", "xtr-site-a:eth1"]
    - endpoints: ["wan-r2:eth4", "xtr-site-a:eth2"]
    - endpoints: ["wan-r1:eth5", "lisp-msmr:eth1"]
    - endpoints: ["wan-r2:eth5", "lisp-msmr:eth2"]
    - endpoints: ["br-r1:eth4",  "xtr-site-b:eth1"]

    # Stretched LISP Mobility Subnet (10.50.0.0/24) at Both Sites
    - endpoints: ["xtr-site-a:eth3", "lisp-a:eth1"]
    - endpoints: ["xtr-site-b:eth2", "lisp-b:eth1"]
"""


def run_cmd(cmd, stdin_text=None, check=True, timeout=60):
    res = subprocess.run(
        cmd,
        input=stdin_text,
        text=True,
        capture_output=True,
        timeout=timeout,
    )
    if check and res.returncode != 0:
        raise RuntimeError(
            f"Command failed ({res.returncode}): {' '.join(cmd)}\nSTDOUT:\n{res.stdout}\nSTDERR:\n{res.stderr}"
        )
    return res.stdout


def cname(node):
    return f"clab-ai-multiprotocol-lab-{node}"


# ---------------------------------------------------------------------------
# 1. Nokia SR Linux v26.7.2 Config Generators (Spines + Leaves)
# ---------------------------------------------------------------------------
def build_srl_spine_cfg(name, lo_ip, leaf_links):
    lines = [
        "enter candidate",
        f"set / interface system0 admin-state enable subinterface 0 ipv4 admin-state enable address {lo_ip}/32",
        "set / network-instance default interface system0.0",
        f"set / network-instance default protocols ospf instance main admin-state enable version ospf-v2 router-id {lo_ip}",
        "set / network-instance default protocols ospf instance main area 0.0.0.0 interface system0.0 passive true",
    ]
    for intf, ip_cidr in leaf_links:
        lines += [
            f"set / interface {intf} admin-state enable subinterface 0 ipv4 admin-state enable address {ip_cidr}",
            f"set / network-instance default interface {intf}.0",
            f"set / network-instance default protocols ospf instance main area 0.0.0.0 interface {intf}.0 interface-type point-to-point",
        ]
    # iBGP EVPN Route Reflector
    lines += [
        f"set / network-instance default protocols bgp admin-state enable autonomous-system 65100 router-id {lo_ip}",
        "set / network-instance default protocols bgp afi-safi evpn admin-state enable",
        "set / network-instance default protocols bgp group evpn-clients peer-as 65100",
        "set / network-instance default protocols bgp group evpn-clients afi-safi evpn admin-state enable",
        "set / network-instance default protocols bgp group evpn-clients afi-safi ipv4-unicast admin-state disable",
        f"set / network-instance default protocols bgp group evpn-clients transport local-address {lo_ip}",
        f"set / network-instance default protocols bgp group evpn-clients route-reflector client true cluster-id {lo_ip}",
    ]
    for leaf_lo in ("10.255.1.11", "10.255.1.12", "10.255.1.13", "10.255.1.14"):
        lines.append(f"set / network-instance default protocols bgp neighbor {leaf_lo} peer-group evpn-clients")
    lines.append("commit stay")
    return "\n".join(lines) + "\n"


def build_srl_leaf_cfg(name, lo_ip, spine_links, mac_vrfs, ip_vrfs, border_ebgp=None):
    lines = [
        "enter candidate",
        f"set / interface system0 admin-state enable subinterface 0 ipv4 admin-state enable address {lo_ip}/32",
        "set / network-instance default interface system0.0",
        f"set / network-instance default protocols ospf instance main admin-state enable version ospf-v2 router-id {lo_ip}",
        "set / network-instance default protocols ospf instance main area 0.0.0.0 interface system0.0 passive true",
        "set / routing-policy policy allow-all default-action policy-result accept",
    ]
    for intf, ip_cidr in spine_links:
        lines += [
            f"set / interface {intf} admin-state enable subinterface 0 ipv4 admin-state enable address {ip_cidr}",
            f"set / network-instance default interface {intf}.0",
            f"set / network-instance default protocols ospf instance main area 0.0.0.0 interface {intf}.0 interface-type point-to-point",
        ]
    # iBGP EVPN overlay client to both spines
    lines += [
        f"set / network-instance default protocols bgp admin-state enable autonomous-system 65100 router-id {lo_ip}",
        "set / network-instance default protocols bgp afi-safi evpn admin-state enable",
        "set / network-instance default protocols bgp group evpn-overlay peer-as 65100",
        "set / network-instance default protocols bgp group evpn-overlay afi-safi evpn admin-state enable",
        "set / network-instance default protocols bgp group evpn-overlay afi-safi ipv4-unicast admin-state disable",
        f"set / network-instance default protocols bgp group evpn-overlay transport local-address {lo_ip}",
        "set / network-instance default protocols bgp neighbor 10.255.1.1 peer-group evpn-overlay",
        "set / network-instance default protocols bgp neighbor 10.255.1.2 peer-group evpn-overlay",
    ]
    if mac_vrfs:
        lines.append("set / interface irb0 admin-state enable")
    for m in mac_vrfs:
        vni = m["vni"]
        irb_id = m["irb_id"]
        lines += [
            f"set / tunnel-interface vxlan0 vxlan-interface {vni} type bridged ingress vni {vni}",
            f"set / interface {m['access_if']} admin-state enable subinterface 0 type bridged",
            f"set / interface irb0 subinterface {irb_id} ipv4 admin-state enable address {m['gw_cidr']} anycast-gw true",
            f"set / interface irb0 subinterface {irb_id} anycast-gw virtual-router-id {irb_id}",
            f"set / interface irb0 subinterface {irb_id} ipv4 arp learn-unsolicited true host-route populate dynamic",
            f"set / network-instance {m['name']} type mac-vrf admin-state enable",
            f"set / network-instance {m['name']} interface {m['access_if']}.0",
            f"set / network-instance {m['name']} interface irb0.{irb_id}",
            f"set / network-instance {m['name']} vxlan-interface vxlan0.{vni}",
            f"set / network-instance {m['name']} protocols bgp-evpn bgp-instance 1 admin-state enable vxlan-interface vxlan0.{vni} evi {vni} ecmp 2",
            f"set / network-instance {m['name']} protocols bgp-vpn bgp-instance 1 route-target export-rt target:65100:{vni} import-rt target:65100:{vni}",
        ]
    for v in ip_vrfs:
        l3_vni = v["l3_vni"]
        lines += [
            f"set / tunnel-interface vxlan0 vxlan-interface {l3_vni} type routed ingress vni {l3_vni}",
            f"set / network-instance {v['name']} type ip-vrf admin-state enable",
            f"set / network-instance {v['name']} vxlan-interface vxlan0.{l3_vni}",
            f"set / network-instance {v['name']} protocols bgp-evpn bgp-instance 1 admin-state enable vxlan-interface vxlan0.{l3_vni} evi {l3_vni} ecmp 2",
            f"set / network-instance {v['name']} protocols bgp-vpn bgp-instance 1 route-target export-rt target:65100:{l3_vni} import-rt target:65100:{l3_vni}",
        ]
        for irb_id in v.get("irbs", []):
            lines.append(f"set / network-instance {v['name']} interface irb0.{irb_id}")
        # Border Leaf eBGP inside VRF-T1
        if border_ebgp and v["name"] == border_ebgp["vrf"]:
            vrf = v["name"]
            for intf, ip_cidr, _peer_ip in border_ebgp["links"]:
                lines += [
                    f"set / interface {intf} admin-state enable subinterface 0 ipv4 admin-state enable address {ip_cidr}",
                    f"set / network-instance {vrf} interface {intf}.0",
                ]
            lines += [
                f"set / network-instance {vrf} protocols bgp admin-state enable autonomous-system 65100 router-id {lo_ip}",
                f"set / network-instance {vrf} protocols bgp afi-safi ipv4-unicast admin-state enable",
                f"set / network-instance {vrf} protocols bgp afi-safi ipv4-unicast multipath ebgp maximum-paths 2",
                f"set / network-instance {vrf} protocols bgp group wan-ebgp peer-as 65200 export-policy [ allow-all ] import-policy [ allow-all ]",
                f"set / network-instance {vrf} protocols bgp group wan-ebgp afi-safi ipv4-unicast admin-state enable",
                f"set / network-instance {vrf} protocols bgp group wan-ebgp timers connect-retry 5 hold-time 15 keepalive-interval 5",
            ]
            for _intf, _ip_cidr, peer_ip in border_ebgp["links"]:
                lines.append(f"set / network-instance {vrf} protocols bgp neighbor {peer_ip} peer-group wan-ebgp")
            # Export eBGP-learned routes into EVPN Type-5 and EVPN Type-5 into eBGP
            lines.append(f"set / network-instance {vrf} ip-forwarding receive-ipv4-check false")
    lines.append("commit stay")
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# 2. FRR 10.3.1 Config Generators (WAN + Branch)
# ---------------------------------------------------------------------------
def build_frr_cfg(hostname, asn, router_id, ifaces, neighbors, networks):
    lines = [
        "frr defaults traditional",
        f"hostname {hostname}",
        "ip forwarding",
        "!",
        "interface lo",
        f" ip address {router_id}/32",
        "!",
    ]
    for ifname, ip_cidr in ifaces:
        lines += [
            f"interface {ifname}",
            f" ip address {ip_cidr}",
            "!",
        ]
    lines += [
        f"router bgp {asn}",
        f" bgp router-id {router_id}",
        " no bgp ebgp-requires-policy",
        " bgp log-neighbor-changes",
        " timers bgp 3 9",
    ]
    for peer_ip, peer_as, extra in neighbors:
        lines.append(f" neighbor {peer_ip} remote-as {peer_as}")
        lines.append(f" neighbor {peer_ip} timers 3 9")
        for ex in extra:
            lines.append(f" neighbor {peer_ip} {ex}")
    lines += [
        " !",
        " address-family ipv4 unicast",
        "  maximum-paths 2",
        "  maximum-paths ibgp 2",
    ]
    for net in networks:
        lines.append(f"  network {net}")
    for peer_ip, _peer_as, _extra in neighbors:
        lines.append(f"  neighbor {peer_ip} next-hop-self")
    lines += [
        " exit-address-family",
        "!",
        "line vty",
        "!",
    ]
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# 3. Cisco IOL XE 17.18.02 Config Generators (LISP MS/MR + xTR-Site-A + xTR-Site-B)
# ---------------------------------------------------------------------------
def build_ios_msmr_cfg():
    return """conf t
hostname LISP-MSMR
ip routing
interface Loopback0
 ip address 10.255.0.10 255.255.255.255
interface Ethernet0/0
 description To-WAN-R1
 ip address 10.100.41.2 255.255.255.252
 no shutdown
interface Ethernet0/1
 description To-WAN-R2
 ip address 10.100.42.2 255.255.255.252
 no shutdown
router bgp 65250
 bgp router-id 10.255.0.10
 bgp log-neighbor-changes
 timers bgp 3 9
 network 10.255.0.10 mask 255.255.255.255
 neighbor 10.100.41.1 remote-as 65200
 neighbor 10.100.42.1 remote-as 65200
 maximum-paths 2
router lisp
 site MOBILITY-SITE
  authentication-key lablispkey
  eid-prefix 10.50.0.0/24 accept-more-specifics
  exit-site
 ipv4 map-server
 ipv4 map-resolver
 exit-router-lisp
end
"""


def build_ios_xtr_a_cfg():
    return """conf t
hostname XTR-SITE-A
ip routing
interface Loopback0
 ip address 10.255.0.11 255.255.255.255
interface Ethernet0/0
 description To-WAN-R1
 ip address 10.100.31.2 255.255.255.252
 no shutdown
interface Ethernet0/1
 description To-WAN-R2
 ip address 10.100.32.2 255.255.255.252
 no shutdown
interface Ethernet0/2
 description Site-A-LISP-Mobile-LAN
 ip address 10.50.0.1 255.255.255.0
 ip proxy-arp
 lisp mobility MOB-SUBNET
 no shutdown
router bgp 65150
 bgp router-id 10.255.0.11
 bgp log-neighbor-changes
 timers bgp 3 9
 network 10.255.0.11 mask 255.255.255.255
 network 10.50.0.0 mask 255.255.255.0
 neighbor 10.100.31.1 remote-as 65200
 neighbor 10.100.32.1 remote-as 65200
 maximum-paths 2
router lisp
 locator-set RLOC-SITE-A
  10.255.0.11 priority 1 weight 100
  exit-locator-set
 dynamic-eid MOB-SUBNET
  database-mapping 10.50.0.0/24 locator-set RLOC-SITE-A
  exit-dynamic-eid
 ipv4 itr map-resolver 10.255.0.10
 ipv4 itr
 ipv4 proxy-itr 10.255.0.11
 ipv4 etr map-server 10.255.0.10 key lablispkey
 ipv4 etr
 exit-router-lisp
end
"""


def build_ios_xtr_b_cfg():
    return """conf t
hostname XTR-SITE-B
ip routing
interface Loopback0
 ip address 10.255.0.12 255.255.255.255
interface Ethernet0/0
 description To-BR-R1
 ip address 10.100.33.2 255.255.255.252
 no shutdown
interface Ethernet0/1
 description Site-B-LISP-Mobile-LAN
 ip address 10.50.0.1 255.255.255.0
 ip proxy-arp
 lisp mobility MOB-SUBNET
 no shutdown
router bgp 65350
 bgp router-id 10.255.0.12
 bgp log-neighbor-changes
 timers bgp 3 9
 network 10.255.0.12 mask 255.255.255.255
 network 10.50.0.0 mask 255.255.255.0
 neighbor 10.100.33.1 remote-as 65300
router lisp
 locator-set RLOC-SITE-B
  10.255.0.12 priority 1 weight 100
  exit-locator-set
 dynamic-eid MOB-SUBNET
  database-mapping 10.50.0.0/24 locator-set RLOC-SITE-B
  exit-dynamic-eid
 ipv4 itr map-resolver 10.255.0.10
 ipv4 itr
 ipv4 proxy-itr 10.255.0.12
 ipv4 etr map-server 10.255.0.10 key lablispkey
 ipv4 etr
 exit-router-lisp
end
"""


def generate_all_configs(configs_dir: Path):
    configs_dir.mkdir(parents=True, exist_ok=True)
    cfgs = {}

    # Spines
    cfgs["spine1"] = build_srl_spine_cfg(
        "spine1", "10.255.1.1",
        [("ethernet-1/1", "10.0.11.1/30"), ("ethernet-1/2", "10.0.12.1/30"),
         ("ethernet-1/3", "10.0.13.1/30"), ("ethernet-1/4", "10.0.14.1/30")],
    )
    cfgs["spine2"] = build_srl_spine_cfg(
        "spine2", "10.255.1.2",
        [("ethernet-1/1", "10.0.21.1/30"), ("ethernet-1/2", "10.0.22.1/30"),
         ("ethernet-1/3", "10.0.23.1/30"), ("ethernet-1/4", "10.0.24.1/30")],
    )

    # Leaves
    cfgs["leaf1"] = build_srl_leaf_cfg(
        "leaf1", "10.255.1.11",
        [("ethernet-1/1", "10.0.11.2/30"), ("ethernet-1/2", "10.0.21.2/30")],
        mac_vrfs=[
            {"name": "mac-t1-net1", "vni": 10010, "irb_id": 10, "gw_cidr": "10.10.1.1/24", "access_if": "ethernet-1/3"},
            {"name": "mac-t2-net1", "vni": 20020, "irb_id": 20, "gw_cidr": "10.20.1.1/24", "access_if": "ethernet-1/4"},
        ],
        ip_vrfs=[
            {"name": "vrf-t1", "l3_vni": 10100, "irbs": [10]},
            {"name": "vrf-t2", "l3_vni": 20200, "irbs": [20]},
        ],
    )
    cfgs["leaf2"] = build_srl_leaf_cfg(
        "leaf2", "10.255.1.12",
        [("ethernet-1/1", "10.0.12.2/30"), ("ethernet-1/2", "10.0.22.2/30")],
        mac_vrfs=[
            {"name": "mac-t1-net1", "vni": 10010, "irb_id": 10, "gw_cidr": "10.10.1.1/24", "access_if": "ethernet-1/3"},
        ],
        ip_vrfs=[
            {"name": "vrf-t1", "l3_vni": 10100, "irbs": [10]},
        ],
    )
    cfgs["leaf3"] = build_srl_leaf_cfg(
        "leaf3", "10.255.1.13",
        [("ethernet-1/1", "10.0.13.2/30"), ("ethernet-1/2", "10.0.23.2/30")],
        mac_vrfs=[
            {"name": "mac-t1-net2", "vni": 10012, "irb_id": 12, "gw_cidr": "10.10.2.1/24", "access_if": "ethernet-1/3"},
            {"name": "mac-t2-net2", "vni": 20022, "irb_id": 22, "gw_cidr": "10.20.2.1/24", "access_if": "ethernet-1/4"},
        ],
        ip_vrfs=[
            {"name": "vrf-t1", "l3_vni": 10100, "irbs": [12]},
            {"name": "vrf-t2", "l3_vni": 20200, "irbs": [22]},
        ],
    )
    cfgs["leaf4"] = build_srl_leaf_cfg(
        "leaf4", "10.255.1.14",
        [("ethernet-1/1", "10.0.14.2/30"), ("ethernet-1/2", "10.0.24.2/30")],
        mac_vrfs=[],
        ip_vrfs=[
            {"name": "vrf-t1", "l3_vni": 10100, "irbs": []},
        ],
        border_ebgp={
            "vrf": "vrf-t1",
            "links": [
                ("ethernet-1/3", "10.100.1.1/30", "10.100.1.2"),
                ("ethernet-1/4", "10.100.2.1/30", "10.100.2.2"),
            ],
        },
    )

    # FRR WAN & Branch
    cfgs["wan-r1"] = build_frr_cfg(
        "WAN-R1", 65200, "10.255.2.1",
        ifaces=[
            ("eth1", "10.100.1.2/30"),
            ("eth2", "10.100.10.1/30"),
            ("eth3", "10.100.20.1/30"),
            ("eth4", "10.100.31.1/30"),
            ("eth5", "10.100.41.1/30"),
        ],
        neighbors=[
            ("10.100.1.1",  65100, []),
            ("10.100.10.2", 65300, []),
            ("10.100.20.2", 65200, []),
            ("10.100.31.2", 65150, []),
            ("10.100.41.2", 65250, []),
        ],
        networks=["10.255.2.1/32"],
    )
    cfgs["wan-r2"] = build_frr_cfg(
        "WAN-R2", 65200, "10.255.2.2",
        ifaces=[
            ("eth1", "10.100.2.2/30"),
            ("eth2", "10.100.11.1/30"),
            ("eth3", "10.100.20.2/30"),
            ("eth4", "10.100.32.1/30"),
            ("eth5", "10.100.42.1/30"),
        ],
        neighbors=[
            ("10.100.2.1",  65100, []),
            ("10.100.11.2", 65300, []),
            ("10.100.20.1", 65200, []),
            ("10.100.32.2", 65150, []),
            ("10.100.42.2", 65250, []),
        ],
        networks=["10.255.2.2/32"],
    )
    cfgs["br-r1"] = build_frr_cfg(
        "BR-R1", 65300, "10.255.3.1",
        ifaces=[
            ("eth1", "10.100.10.2/30"),
            ("eth2", "10.100.11.2/30"),
            ("eth3", "10.60.0.1/24"),
            ("eth4", "10.100.33.1/30"),
        ],
        neighbors=[
            ("10.100.10.1", 65200, []),
            ("10.100.11.1", 65200, []),
            ("10.100.33.2", 65350, []),
        ],
        networks=["10.255.3.1/32", "10.60.0.0/24"],
    )

    # Cisco IOL XE LISP Nodes
    cfgs["lisp-msmr"] = build_ios_msmr_cfg()
    cfgs["xtr-site-a"] = build_ios_xtr_a_cfg()
    cfgs["xtr-site-b"] = build_ios_xtr_b_cfg()

    for node, content in cfgs.items():
        (configs_dir / f"{node}.cfg").write_text(content)
    return cfgs


# ---------------------------------------------------------------------------
# 4. Live Push Functions (Zero Pre-Configuration — Pushed Live Over CLIs)
# ---------------------------------------------------------------------------
def push_srl(node, cfg_text):
    out = run_cmd(["sudo", "-n", "docker", "exec", "-i", cname(node), "sr_cli"], stdin_text=cfg_text, timeout=60)
    if "All changes have been committed" not in out:
        raise RuntimeError(f"SR Linux commit failed on {node}:\n{out}")
    return out


def push_frr(node, cfg_text):
    # Apply config live into running zebra + bgpd (started clean by watchfrr) via vtysh -b
    setup_sh = (
        "cat > /etc/frr/frr.conf <<'FRRCFG'\n"
        + cfg_text
        + "FRRCFG\n"
        "chown frr:frr /etc/frr/frr.conf && "
        "vtysh -b"
    )
    run_cmd(["sudo", "-n", "docker", "exec", cname(node), "sh", "-c", setup_sh], timeout=40)


def push_iol(node, cfg_text):
    out = run_cmd(["sudo", "-n", "docker", "exec", "-i", cname(node), "iol-cli"], stdin_text=cfg_text, timeout=90)
    return out


def push_host(node, ip_cidr, gw):
    cmd = (
        f"ip addr flush dev eth1 2>/dev/null || true; "
        f"ip addr add {ip_cidr} dev eth1; "
        f"ip link set eth1 up; "
        f"ip route replace default via {gw} dev eth1"
    )
    run_cmd(["sudo", "-n", "docker", "exec", cname(node), "sh", "-c", cmd], timeout=20)


def push_all_live(configs_dir: Path, verbose=True):
    cfgs = generate_all_configs(configs_dir)

    if verbose:
        print("\n[1/4] Configuring Site A DC Fabric (6 x Nokia SR Linux v26.7.2: OSPF + iBGP EVPN + VXLAN)...", flush=True)
    for node in ("spine1", "spine2", "leaf1", "leaf2", "leaf3", "leaf4"):
        push_srl(node, cfgs[node])
        if verbose:
            print(f"  [OK] {node:10s} committed via sr_cli", flush=True)

    if verbose:
        print("\n[2/4] Configuring BGP WAN Core & Site B Branch (3 x FRR 10.3.1: AS 65200 / AS 65300)...", flush=True)
    for node in ("wan-r1", "wan-r2", "br-r1"):
        push_frr(node, cfgs[node])
        if verbose:
            print(f"  [OK] {node:10s} configured & bgpd started via vtysh/frr", flush=True)

    if verbose:
        print("\n[3/4] Configuring LISP Control Plane & Site xTRs (3 x Cisco IOL XE 17.18.02)...", flush=True)
    for node in ("lisp-msmr", "xtr-site-a", "xtr-site-b"):
        push_iol(node, cfgs[node])
        if verbose:
            print(f"  [OK] {node:10s} configured via Cisco IOS-XE console", flush=True)

    if verbose:
        print("\n[4/4] Configuring 8 Alpine Test Hosts across every segment...", flush=True)
    for hnode, hinfo in DEFAULT_PLAN["hosts"].items():
        push_host(hnode, hinfo["ip"], hinfo["gw"])
        if verbose:
            print(f"  [OK] {hnode:10s} {hinfo['ip']:14s} gw {hinfo['gw']:10s} ({hinfo['segment']})", flush=True)


if __name__ == "__main__":
    import sys
    base = Path(__file__).resolve().parent.parent
    topo = base / "topology.clab.yml"
    if len(sys.argv) > 1 and sys.argv[1] == "deploy":
        topo.write_text(TOPOLOGY_YAML)
        print(f"Wrote {topo} (20 containers)")
        subprocess.run(["sudo", "-n", "containerlab", "deploy", "-t", str(topo), "--reconfigure"], check=True)
        print("Waiting 14s for Cisco IOL XE & SR Linux daemons to initialize...", flush=True)
        time.sleep(14)
        push_all_live(base / "configs", verbose=True)
    elif len(sys.argv) > 1 and sys.argv[1] == "destroy":
        subprocess.run(["sudo", "-n", "containerlab", "destroy", "-t", str(topo), "--cleanup"], check=False)
