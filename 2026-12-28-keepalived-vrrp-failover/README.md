# Keepalived gateway failover with real traffic

A gateway passes packets between networks. Two gateways share the job here. Keepalived uses the Virtual Router Redundancy Protocol (VRRP) to decide which gateway holds the two shared addresses. The client keeps the same route through both tests.

## Run the test

Use a disposable Linux Docker host with Docker Compose 2.36 or newer, support for the macvlan network driver and internet access for Alpine packages. Run from this folder in a Linux shell. Save the files with Unix line endings. Check that the two networks below and the project name keepalived-demo are free first.

```sh
sh demo.sh
```

The script starts four Alpine Linux containers. It installs Keepalived and the tcpdump packet reader on both gateways, sets the two routes, shows announcements, sends pings, cuts one link at a time and restores it. The script removes the group on exit. If interrupted during cleanup, use `sh cleanup.sh` for this project only.

## Follow a packet

| Role | Client side | Target side |
| --- | --- | --- |
| Client | 10.217.10.50 | — |
| A (score 150) | 10.217.10.11 | 10.217.20.11 |
| B (score 100) | 10.217.10.12 | 10.217.20.12 |
| Shared | 10.217.10.100 | 10.217.20.100 |
| Target | — | 10.217.20.60 |

- The two /24 networks use separate virtual links. Neither attaches to a physical network card. The gateways have an extra Docker link, eth2, for downloads. The lab publishes no host ports.
- The client sends to the target through the shared address on eth0. The active gateway passes it out eth1. The target replies through the shared address on its own side.
- The gateway files a.conf and b.conf are copied to /etc/keepalived/keepalived.conf inside separate containers. Both listen at first. A has the higher score. Both use group 51 and announce once a second when active.
- The first cut takes down A's eth0 during a running ping. Look for gaps in reply numbers and check which gateway has both extra addresses. The loss count depends on timing. After recovery, A can take the role back.
- The second cut takes down A's eth1. The track_interface setting makes A step aside even with a working client link.

## Try it one step at a time

Read demo.sh and run the Docker commands in order. In place of the background ping, run the 23-request ping in a second terminal. Cut A's client link while replies arrive. Wait for the final totals before restoring it. Finish with `sh cleanup.sh`.

If both gateways take the addresses, check the group number and whether protocol 112 can reach the other gateway. If the addresses move but replies stop, check forwarding, the target's return route and the local hardware address saved at each end. A working ping does not prove an open application connection survived.

The containers have permission to change their own network settings. These tests share one host and do not protect against losing that host. Keep the settings on a test network.

[Keepalived upstream source](https://github.com/acassen/keepalived)
