# PowerDNS Authoritative REST API Zone Automation & AXFR ACL Lab (GNS3 Demo #50)

Build and verify a 100% air-gapped 3-zone DNS automation lab in GNS3 using **[PowerDNS/pdns](https://github.com/PowerDNS/pdns)** (4,558★ on GitHub).

## Learning Objectives
- Protect the PowerDNS Authoritative HTTP REST API (`:8081`) at both the perimeter firewall (`Edge-FRR-FW` drops untrusted client access) and `webserver-allow-from`.
- Programmatically create zone `corp.lab.` (`HTTP 201`) and perform zero-downtime live blue/green `PATCH /rrsets` cutovers (`api.corp.lab` `172.16.50.100 -> 172.16.50.200` + `canary.corp.lab -> 172.16.50.201`).
- Enforce `allow-axfr-ips` so untrusted `Client-Resolver` AXFR zone transfers are REFUSED while authorized `NetAuto-Controller` succeeds.
- Capture real PowerDNS REST API (`TCP/8081`) and DNS/AXFR (`UDP/TCP 53`) packets on `Edge-FRR-FW eth1`.

## Topology & IP Plan

![Topology](gns3/topology.png)

## Two Replication Paths
- **Option A:** Import `gns3/powerdns-rest-api-zone-automation.gns3project` in GNS3, then run `python3 scripts/setup_lab.py && python3 scripts/verify.py`.
- **Option B:** Run `python3 scripts/build_gns3_lab.py && python3 scripts/setup_lab.py && python3 scripts/verify.py`.

## Cleanup
Stop all nodes and close project `ag-demo-powerdns-rest-api-zone-automation` in GNS3 when finished.
