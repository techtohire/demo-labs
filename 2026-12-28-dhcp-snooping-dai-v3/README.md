# DHCP snooping and Dynamic ARP Inspection

Reproduce both decisions on an isolated GNS3 project. Keep all four links inside the project. Do not attach a Cloud, a production LAN or an external uplink.

## Equipment

Use a licensed **Cisco IOSvL2 2020 (CML)** QEMU template with `cisco-iosvl2/cisco-iosvl2-2020.qcow2`. The recorded switch reported Cisco vios_l2 15.2(20200924:215240). Use four **CML Alpine 3.23.3 Host** nodes. Images and credentials are excluded. The recording used GNS3 2.2.63 on Windows with WHPX and serial Telnet consoles. The lab has no web UI.

| IOS port | Host | Address | DHCP trust | ARP trust |
| --- | --- | --- | --- | --- |
| Gi0/0 | LeaseServer | 192.0.2.2/24 | Yes | Yes |
| Gi0/1 | Client | DHCP | No | No |
| Gi0/2 | RogueServer | 192.0.2.3/24 | No | No |
| Gi0/3 | ConflictHost | Initially unnumbered | No | No |

Connect each host's eth0 directly to the listed port. All four ports use VLAN 30. There is no gateway. Use local test accounts and a privileged shell on the hosts. Provision the Alpine image using its supported day-zero configuration with your own temporary account. On this build the guest reads node.cfg on a disc labeled cfg. We used WHPX with kernel-irqchip=off on these nodes. The Windows server failed to start several per-host uBridge helpers, so the recording used GNS3's bundled uBridge for four independent point-to-point connections using the ports assigned to these links. Use normal GNS3 links when available. Never copy another project's UDP assignments.

## Establish a baseline

1. Start the nodes. Disable automatic DHCP clients on the four isolated test interfaces before assigning static addresses. Confirm the address after stopping a background client since it may remove the address on exit.
2. On LeaseServer run `ip addr add 192.0.2.2/24 dev eth0`. On RogueServer run `ip addr add 192.0.2.3/24 dev eth0`. Bring up eth0 on each host. Keep both services stopped for now.
3. Copy authorized.conf to /tmp/pool on LeaseServer and test-server.conf to /tmp/pool on RogueServer. Use Unix line endings without a byte order mark. On each server run `mkdir -p /var/lib/udhcpd`, then `touch /var/lib/udhcpd/udhcpd.leases`.
4. Enter privileged mode on IOS. Follow switch.txt one command at a time through the first binding check. PortFast is appropriate here because each port terminates on one host. Option 82 insertion is disabled for this direct exchange. Review relay requirements separately on routed networks.
5. On LeaseServer run `udhcpd -f /tmp/pool > /tmp/lease.log 2>&1 &`. On Client run `udhcpc -n -q -i eth0`. Compare the lease with `tail /tmp/lease.log` on LeaseServer. Check `show ip dhcp snooping binding` on IOS. Expect the client's MAC, leased address, remaining lifetime, VLAN 30 and Gi0/1. The recording learned 192.0.2.108. Your address can differ.
6. Complete switch.txt. Verify that inspection is active and the client port is untrusted. Record the starting counters. Capture each link separately in GNS3. For Ethernet PCAP files in little-endian classic format, run `python packets.py` from the capture directory to compare recent DHCP transaction IDs and ARP sender fields. The reader expects untagged IPv4 DHCP and Ethernet ARP.

## Compare the enforcement decisions

**Server messages.** This IOS build forwarded the client's discover only toward trusted interfaces. A silent second server by itself proves nothing. In the disconnected lab we started the second BusyBox service with the same launch command as LeaseServer, paused that specific background job, temporarily enabled DHCP trust on Gi0/2 to queue one discovery, and renewed the client. We removed DHCP trust on Gi0/2 and verified only Gi0/0 was trusted before resuming that same job. Never open a live access port this way. The delayed offer arrived after client selection. Match its transaction ID on the rogue capture, verify its absence at the client, and check the DHCPOFFER denial plus the untrusted-drop delta. Stop the test service. Its address probe can independently produce an ARP request denial.

**Conflicting reply.** Compare the client binding with a single unsolicited reply from ConflictHost claiming the same IP with its own MAC. In this isolated test the fourth interface temporarily held the duplicate address. Remove it immediately after the test. Look for a reply denial on Gi0/3 and an increment in the DHCP Drops column of the inspection statistics. That column counts ARP checks against DHCP information. Use the separate DHCP snooping counters for rejected offers.

**State loss.** Confirm that `arping -c 1 -I eth0 192.0.2.2` works on Client. Only on a disposable switch with a single test binding, `clear ip dhcp snooping binding *` removes all dynamic entries. Confirm the empty table. Repeat the probe and look for a request denial on Gi0/1. Reacquire the lease with the client command above. Verify the restored row and repeat the probe. Leave the client port untrusted.

## Rollout and teardown

Trace authorized ingress paths during failover, inventory static mappings, test binding restoration after restart, and measure ARP bursts before choosing limits. A trusted ARP path bypasses inspection for every sender behind that port. Compare counter changes over a known interval with the VLAN, interface and sender in the logs.

Stop and remove only the disposable project. Delete any temporary account media and restrict packet captures to the lab. Do not distribute vendor images.
