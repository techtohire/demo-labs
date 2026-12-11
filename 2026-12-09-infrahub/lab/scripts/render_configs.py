#!/usr/bin/env python3
"""Query Infrahub GraphQL on a chosen branch and render router BGP/interface configs."""
from __future__ import annotations

import argparse
import json
import os
import urllib.request

QUERY = """
query InfraDevices {
  InfraDevice {
    edges {
      node {
        hostname { value }
        mgmt_ip { value }
        role { value }
        platform { value }
        local_asn { value }
        status { value }
        site { node { name { value } } }
        interfaces {
          edges {
            node {
              name { value }
              ip_prefix { value }
              description { value }
              enabled { value }
            }
          }
        }
        bgp_sessions {
          edges {
            node {
              name { value }
              peer_ip { value }
              remote_asn { value }
              description { value }
            }
          }
        }
      }
    }
  }
}
"""


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--branch", default="main")
    p.add_argument("--device", default="")
    args = p.parse_args()

    addr = os.environ.get("INFRAHUB_ADDRESS", "http://127.0.0.1:8000").rstrip("/")
    url = f"{addr}/graphql/{args.branch}"
    headers = {"Content-Type": "application/json"}
    token = os.environ.get("INFRAHUB_API_TOKEN", "")
    if token:
        headers["X-INFRAHUB-KEY"] = token

    req = urllib.request.Request(
        url,
        data=json.dumps({"query": QUERY}).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    edges = data.get("data", {}).get("InfraDevice", {}).get("edges", [])
    print(f"=== Branch: {args.branch} | Devices: {len(edges)} ===")
    for edge in edges:
        n = edge["node"]
        host = n["hostname"]["value"]
        if args.device and args.device not in host:
            continue
        site = n["site"]["node"]["name"]["value"]
        mgmt = n["mgmt_ip"]["value"]
        asn = n["local_asn"]["value"]
        print(f"\n! --- {host} ({n['role']['value']} @ {site}, {n['platform']['value']}) ---")
        print(f"hostname {host.split('.')[0]}")
        for ie in n["interfaces"]["edges"]:
            it = ie["node"]
            state = "no shutdown" if it["enabled"]["value"] else "shutdown"
            print(f"interface {it['name']['value']}")
            if it["description"]["value"]:
                print(f" description {it['description']['value']}")
            if it["ip_prefix"]["value"]:
                print(f" ip address {it['ip_prefix']['value']}")
            print(f" {state}")
        bgps = n["bgp_sessions"]["edges"]
        if bgps:
            rid = mgmt.split("/")[0]
            print(f"router bgp {asn}")
            print(f" bgp router-id {rid}")
            for be in bgps:
                b = be["node"]
                print(f" neighbor {b['peer_ip']['value']} remote-as {b['remote_asn']['value']}")
                if b["description"]["value"]:
                    print(f" neighbor {b['peer_ip']['value']} description {b['description']['value']}")


if __name__ == "__main__":
    main()
