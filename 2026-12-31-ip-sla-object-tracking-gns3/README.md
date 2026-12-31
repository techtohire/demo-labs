# IP SLA and object tracking on Cisco IOSv

GNS3 project: `live-demo-ip-sla-object-tracking-gns3-31dec`.

Routers: three instances of the installed **Cisco IOSv 15.9.3-M12 (CML)** template, using `cisco-iosv/cisco-iosv-15-9-3-m12.qcow2`. Endpoints: two instances of **CML Alpine 3.23.3 Host**, using `cml-alpine/alpine-base-3-23-3.qcow2`.

| Link | Left | Right | Subnet |
|---|---|---|---|
| Client to edge | CLIENT Ethernet0, 10.10.0.2 | EDGE GigabitEthernet0/0, 10.10.0.1 | 10.10.0.0/30 |
| Primary transit | EDGE GigabitEthernet0/1, 10.10.1.1 | PRIMARY GigabitEthernet0/0, 10.10.1.2 | 10.10.1.0/30 |
| Backup transit | EDGE GigabitEthernet0/2, 10.10.2.1 | BACKUP GigabitEthernet0/0, 10.10.2.2 | 10.10.2.0/30 |
| Primary to server | PRIMARY GigabitEthernet0/1, 10.10.3.1 | SERVER Ethernet0, 10.10.3.2 | 10.10.3.0/30 |
| Backup to server | BACKUP GigabitEthernet0/1, 10.10.4.1 | SERVER Ethernet1, 10.10.4.2 | 10.10.4.0/30 |

SERVER loopback service address: 10.10.100.10/32. No VLANs are used.

EDGE schedules ICMP echo to SERVER's primary-facing address using GigabitEthernet0/1. Track 1 follows the probe. The tracked primary static route targets the service address through PRIMARY; the floating route uses BACKUP with administrative distance 200. A PRIMARY ACL can deny only the probe while the transit interface stays up.

Provision `iperf3` on both Alpine endpoints with `apk add iperf3` using a temporary GNS3 NAT attachment, then remove NAT before the demo. The server uses a return route through PRIMARY and disables reverse path filtering on its two endpoint interfaces, as shown in `SERVER.sh`; this allows the controlled asymmetric backup case. The server runs `iperf3 -s -D -B 10.10.100.10`. Use `CLIENT.sh` for endpoint addressing. Run `EDGE.cfg`, `PRIMARY.cfg`, and `BACKUP.cfg` on their named Cisco consoles, then follow `fault-and-repair.txt` for the probe block and recovery.
