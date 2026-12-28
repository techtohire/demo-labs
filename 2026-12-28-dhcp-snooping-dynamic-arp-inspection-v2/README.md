# DHCP snooping and Dynamic ARP Inspection on a lab switch

Compare three independent records from one transaction. The switch records the ingress verdict, the DHCP service records its lease, and tcpdump records what the client actually received.

## Scope

Use a disposable Linux Docker engine with namespace and veth support. This demonstration uses a privileged container for nested network namespaces. Review the scripts and use an isolated test machine. Keep all three links private. Do not attach a production network, bridge or external interface. No host ports are published.

The Python switch forwards Ethernet traffic in user space on three veth ports. It floods admitted frames across the other ports. There is no separate kernel bridge or vendor appliance. The Docker uplink supplies package access only.

| Switch | Peer namespace | Address | Role |
| --- | --- | --- | --- |
| p1 | client | 192.0.2.40/24 via DHCP | Inspected edge |
| p2 | server | 192.0.2.1/24 | Trusted DHCP and ARP ingress |
| p3 | test | 192.0.2.3/24 | Inspected edge offering 192.0.2.90 |

Each namespace uses a LAN interface named `lan`. Its MAC suffix matches the port number. The service instances share the filesystem but use different run files. The switch reads `policy.json` once at startup and periodically exports counters and active bindings under `/run`.

## Run the experiment

Start in this dated directory with Docker and the local image available. If necessary, get the base with `docker pull python:3.12-alpine`. Check for name collisions before starting. Use one command at a time. Run cleanup on exit, including after failures.

```sh
docker image inspect python:3.12-alpine --format '{{.Id}}'
docker network create --label owner=dhcpdai-v2-demo dhcpdai-v2-demo-net
sh start.sh
docker exec -it dhcpdai-v2-demo-switch sh
```

Inside the container, install dependencies. The links helper disables TX offload so raw socket copies carry completed checksums. The two DHCP instances each offer one address for an hour.

```sh
apk add --no-progress --no-cache iproute2 dnsmasq ethtool tcpdump iputils-arping
sh links.sh
ip -n client -br link show lan
ip netns exec server ethtool -k lan | grep '^tx-checksumming:'
cat policy.json
sh servers.sh
python switch.py > /run/events 2>&1 &
cat /run/bindings
```

Wait for an empty table with column headings. Start the client capture and confirm the listening line before acquiring a lease.

```sh
ip netns exec client tcpdump -ni lan -U -w /run/client.pcap 'udp port 67' 2>/run/cap.log &
cat /run/cap.log
sh lease.sh
ip -n client -br -4 addr show dev lan
cat /run/events
cat /run/bindings
cat /run/server.leases
grep DHCPOFFER /run/test.log
tcpdump -nn -t -r /run/client.pcap
```

Compare transaction IDs in the switch log. Both offers should arrive, in either order. Check for a p3 offer drop and p2 acknowledgment associated with p1. Only the approved server should appear as a reply source in the client capture. The client exits after configuring the address. There is no renewal daemon.

### Compare sender claims

Use only these disconnected lab namespaces. The first request should receive a reply. The second uses a duplicate address on the test link and should time out. A timeout is insufficient evidence on its own. Check for the corresponding p3 rejection before removing the duplicate.

```sh
ip netns exec client arping -I lan -c 1 -w 1 192.0.2.1
grep 'PASS ARP' /run/events
ip -n test addr add 192.0.2.40/32 dev lan
ip -n test -br -4 addr show dev lan
ip netns exec test arping -I lan -s 192.0.2.40 -c 1 -w 1 192.0.2.1
grep '^p3 DROP ARP' /run/events
ip -n test addr del 192.0.2.40/32 dev lan
```

### Lose and restore the binding

The marker clears dynamic switch state on the next loop. Wait a second, then confirm that the table is empty while the client's address remains installed. The failed probe should now increment the p1 rejection counter. Reacquire the lease and repeat without changing policy.

```sh
touch /run/forget
cat /run/bindings
ip -n client -br -4 addr show dev lan
ip netns exec client arping -I lan -c 1 -w 1 192.0.2.1
grep '^p1 DROP ARP' /run/events
sh lease.sh
cat /run/bindings
ip netns exec client arping -I lan -c 1 -w 1 192.0.2.1
grep DROP /run/counts
exit
```

## Cleanup

Run from the dated directory on the Docker host, even after a failed test. The cleanup script checks the owner label. It removes the lab container and its network, leaving the cached image in place.

```sh
sh cleanup.sh
```

## Boundaries and references

This example handles ordinary untagged Ethernet, IPv4 DHCP broadcasts and Ethernet/IPv4 ARP for the scripted tests. The ACK must match a pending request within 15 seconds. The switch checks the sender against the port, MAC and leased address, and expires bindings in memory. It does not model all invalid inputs, relay handling, VLANs, database persistence, release handling, rate limiting or high availability. See `limits.txt` and `rollout.txt` before comparing with hardware.

- [Upstream iproute2 repository](https://git.kernel.org/pub/scm/network/iproute2/iproute2.git/)
- [Upstream iputils repository](https://github.com/iputils/iputils)
- [dnsmasq](https://thekelleys.org.uk/dnsmasq/doc.html)
- [Upstream tcpdump repository](https://github.com/the-tcpdump-group/tcpdump)
- [Cisco DAI troubleshooting guide](https://www.cisco.com/c/en/us/support/docs/switches/lan-switch-software/222274-troubleshoot-dynamic-arp-inspection-dai.html)
