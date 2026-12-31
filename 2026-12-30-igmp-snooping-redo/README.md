# IGMP snooping on Cisco IOSvL2 in GNS3

Real-device live lab for **Live Demo: IGMP Snooping on Real Cisco Devices in GNS3**.

## Installed templates

| Node | Role | Installed GNS3 template |
| --- | --- | --- |
| SW1 | VLAN 10 switch and IGMP snooping | Cisco IOSvL2 2020 (CML) |
| R1 | IGMP querier and multicast router | Cisco IOSv 15.9.3-M12 (CML) |
| SRC | UDP source | CML Alpine 3.23.3 Host |
| RX-JOIN | Subscribed receiver | CML Alpine 3.23.3 Host |
| RX-NOJOIN | Unsubscribed receiver | CML Alpine 3.23.3 Host |

The devices run on the GNS3 server on mydell1. No Internet connection is required. See [diagram.svg](diagram.svg) for the exact link and address plan.

## Repeat the test

1. Apply [SW1.cfg](SW1.cfg) and [R1.cfg](R1.cfg) on the Cisco consoles. Configure the Alpine IP addresses with [hosts.sh](hosts.sh), typing each command on the corresponding host.
2. Stop any endpoint `iperf` and `tcpdump` processes. To reset snooping state on this IOSvL2 image, enter `no ip igmp snooping vlan 10`, then `ip igmp snooping vlan 10`. Confirm the group table is empty with `show ip igmp snooping groups` before joining the receiver.
3. On RX-JOIN, run `iperf -s -u -B 239.10.10.10 -i 1 &`. SW1 should learn group `239.10.10.10` on `Gi0/2` and show `Gi0/0(dynamic)` as its mrouter port.
4. Capture on both receivers with `tcpdump -ni eth0 udp and dst host 239.10.10.10`. On SRC, run `iperf -c 239.10.10.10 -u -b 100K -t 15 -i 1`. RX-JOIN should receive UDP; RX-NOJOIN should not.
5. Disable snooping with `no ip igmp snooping vlan 10` and repeat the traffic. RX-NOJOIN should capture flooded UDP. Re-enable snooping and restart the RX-JOIN server to send a fresh report.
6. Shut down R1 `Gi0/0`. Check the group table immediately, then again after the real membership timer expires. Restore the interface with `no shutdown` and check the group and mrouter tables again.

This IOSvL2 image rejected `clear ip igmp snooping groups` in preflight. The VLAN snooping toggle above is the verified reset method. Exact observations depend on the timing of IGMP reports and the test sender.
