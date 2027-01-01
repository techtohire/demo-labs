# LISP on real Cisco IOSv routers in GNS3

This lab uses three **Cisco IOSv 15.9.3-M12 (CML)** QEMU nodes and two **CML Alpine 3.23.3 Host** QEMU nodes. Routers run Cisco IOSv on their own telnet consoles. Alpine nodes are endpoints only.

## Topology

| Link | Left interface / address | Right interface / address |
|---|---|---|
| MS-MR ↔ XTR-A | MS-MR GigabitEthernet0/0, 10.0.12.1/30 | XTR-A GigabitEthernet0/0, 10.0.12.2/30 |
| MS-MR ↔ XTR-B | MS-MR GigabitEthernet0/1, 10.0.23.1/30 | XTR-B GigabitEthernet0/0, 10.0.23.2/30 |
| XTR-A ↔ HOST-A | XTR-A GigabitEthernet0/1, 192.168.10.1/24 | HOST-A eth0, 192.168.10.10/24 |
| XTR-B ↔ HOST-B | XTR-B GigabitEthernet0/1, 192.168.20.1/24 | HOST-B eth0, 192.168.20.10/24 |

Loopback0 locators: MS-MR 10.0.0.1/32, XTR-A 10.0.0.11/32, XTR-B 10.0.0.22/32. OSPF area 0 carries the transit links and loopbacks. The endpoint subnets are LISP EIDs and are absent from OSPF. There are no VLANs. See `network-diagram.png`.

## Files

- `MS-MR.cfg`, `XTR-A.cfg`, `XTR-B.cfg`: Cisco IOSv configurations with a key placeholder. Replace `REPLACE_WITH_LAB_KEY` with the same throwaway key on all three devices.
- `HOST-A.txt`, `HOST-B.txt`: endpoint commands.
- `live-data.pcap`: real GNS3 underlay capture started on the map during the recorded host traffic. Filter `udp.port == 4341` to inspect LISP data encapsulation.
- `lisp-underlay.pcap`: the earlier preflight capture from the same routed link.

## Verify

1. `show ip ospf neighbor` on MS-MR: both xTR neighbors should be FULL.
2. `show lisp site` on MS-MR: both sites should be up.
3. `show ip lisp database` on each xTR: the local EID prefix and reachable locator should appear.
4. Ping HOST-B from HOST-A, then run `show ip lisp map-cache` on XTR-A. The remote EID should have a complete map reply with XTR-B's locator.
5. Change XTR-B's map-server key to a different throwaway value. Clear SITE-B on MS-MR and the remote map cache on XTR-A. The site should go down and the host ping should fail. Restore the shared key. Wait for a negative cache entry to expire, then verify registration and traffic again.

Do not use this example key in production. This lab does not need internet access.
