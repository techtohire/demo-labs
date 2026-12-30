# IGMP snooping on Cisco IOSvL2 in GNS3

This lab uses installed Cisco Modeling Labs images on GNS3 2.2.63 running on an Ubuntu KVM host. The switch is **Cisco IOSvL2 2020 (CML)** (`cisco-iosvl2/cisco-iosvl2-2020.qcow2`). The router is **Cisco IOSv 15.9.3-M12 (CML)** (`cisco-iosv/cisco-iosv-15-9-3-m12.qcow2`). The source and two receivers use **CML Alpine 3.23.3 Host** (`cml-alpine/alpine-base-3-23-3.qcow2`). No Internet connection is needed.

| Node | Role | Interface | Address | Switch port |
| --- | --- | --- | --- | --- |
| R1 | IGMP querier, PIM router | Gi0/0 | 10.10.10.1/24 | SW1 Gi0/0 |
| SRC | UDP multicast source | eth0 | 10.10.10.10/24 | SW1 Gi0/1 |
| RX-JOIN | IGMP subscriber | eth0 | 10.10.10.20/24 | SW1 Gi0/2 |
| RX-NOJOIN | Unsubscribed capture host | eth0 | 10.10.10.30/24 | SW1 Gi0/3 |

All four switch ports are access ports in VLAN 10. The test group is `239.10.10.10`, UDP port 5001, with `iperf` at 100 Kbit/s.

## Build

Create one project from the installed templates. Connect the ports exactly as shown in [diagram.svg](diagram.svg). Configure SW1 and R1 from their telnet consoles using [SW1.cfg](SW1.cfg) and [R1.cfg](R1.cfg). Log in to each Alpine host as `root` and use [hosts.sh](hosts.sh) as a command reference. The host commands are plain commands to type in each host console, not an emulated switch or router.

## Verify

Start `iperf -s -u -B 239.10.10.10 -i 1` on RX-JOIN. On SW1, `show ip igmp snooping groups` should show `239.10.10.10` on Gi0/2 and `show ip igmp snooping mrouter` should show Gi0/0. Start `tcpdump -ni eth0 udp and dst host 239.10.10.10` on RX-NOJOIN and send `iperf -c 239.10.10.10 -u -b 100K -t 15 -i 1` from SRC. RX-JOIN receives traffic; RX-NOJOIN captures zero packets.

For the flooding test, enter `no ip igmp snooping vlan 10` on SW1, then repeat the source run. RX-NOJOIN captured 10 of 10 selected UDP packets in the preflight. Restore `ip igmp snooping vlan 10`; restart the RX-JOIN server to send a new join. Avoid claiming that re-enabling snooping instantly reconstructs old membership: the table was initially empty after re-enable.

The querier test uses `shutdown` and `no shutdown` on R1 Gi0/0. The group remains briefly after shutdown; observe the table until the membership timer expires before describing aging. The router's configured IGMP query interval is 10 seconds and max response time is 2 seconds.
