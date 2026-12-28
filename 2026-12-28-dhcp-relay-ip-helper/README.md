# DHCP relay across two subnets

Trace one BusyBox udhcpc transaction through a dnsmasq relay to a separate dnsmasq server. First leave the relay off. Then activate it without changing the server, routes or client command. Compare both links with the client and server records.

| Role | Network namespace | Interface | Configuration |
| --- | --- | --- | --- |
| Client | client | eth1 on 10.44.1.0/24 | bound.sh |
| Relay router | container default | client 10.44.1.1/24 and server 10.44.2.1/24 | relay.conf |
| Server | server | eth1 10.44.2.10/24 | server.conf |

Two veth pairs connect the router to the endpoints. Docker's bridge provides package access. No host ports are published. Processes share the container filesystem. The wrapper `sh in ROLE ...` enters only the target network namespace. Its target PIDs live in /run.

## Run on a disposable Linux Docker host

Use Docker Compose, Internet access for Alpine packages and an unused project name matching the commands below. The lab expects rootful Docker with NET_ADMIN and SYS_ADMIN for link and namespace creation. Review the files before use. Use LF line endings and preserve execute permissions on bound.sh. Start in this directory with no prior instance running.

```sh
docker compose -p dhcprelay-demo up -d
docker exec -it dhcprelay-demo-relay sh
```

Run the remaining setup inside the container at /lab. Run each command separately. Check each result before continuing.

```sh
apk add --no-cache iproute2-minimal dnsmasq tcpdump
sh links.sh
ip -br -4 addr
sh in client ip -br link
sh in server ip route
sh in server dnsmasq -C server.conf
head -n 5 /run/server.log
```

The server needs a route to the client link via the router because replies target giaddr. The scope uses an explicit mask for that remote network.

## Baseline with the server listening

```sh
sh capture.sh before
sh in client udhcpc -i eth1 -B -n -q -t 1 -T 5 -s /lab/bound.sh
kill -INT $(cat /run/before.pid)
tcpdump -nn -r /run/before.pcap
sh in client ip -4 addr show dev eth1
```

Expect the client command to fail after one broadcast. Check for a client arrival without an upstream copy. The interface should have no IPv4 address.

## Enable the helper and repeat

```sh
dnsmasq --test -C relay.conf
dnsmasq -C relay.conf
sh capture.sh after
sh in client udhcpc -i eth1 -B -n -q -t 1 -T 5 -s /lab/bound.sh
kill -INT $(cat /run/after.pid)
tcpdump -nn -r /run/after.pcap
```

Decode in the original router namespace to preserve interface index mappings. Run `sh packet.sh 1` through `sh packet.sh 8` individually. The filter extracts selected fields from tcpdump in capture order. It skips checksum validation. If there are retries or extra messages, use the full trace and correlate transaction ID and client identity instead of assuming fixed positions.

| Records in a clean run | What to verify |
| --- | --- |
| 1 and 2 | Discover enters on client. The upstream copy adds giaddr and a relay hop. |
| 3 and 4 | Offer goes to the relay on UDP 67. The client requested broadcast delivery on UDP 68. |
| 5 and 6 | Request carries the selected address and server in options 50 and 54. |
| 7 and 8 | ACK returns through the helper. Compare Your-IP, lease duration and router option. |

## Verify the result

```sh
cat /run/binding
cat /run/leases
sh in client ip -4 addr show dev eth1
sh in client ip route
sh in client ping -c 2 10.44.2.10
grep -E 'DHCP(DISCOVER|OFFER|REQUEST|ACK)' /run/server.log
grep -E 'option: (58|59)' /run/server.log
```

The client hook applies the address and route after ACK. The client exits with -q, so the kernel address can outlive the lease. Tear down after the test. For a renewal study use a persistent lease manager and verify direct unicast renewal separately. See rollout.txt for deployment checks.

If a forwarded Discover gets no response, verify the destination, server logs and remote scope. If an Offer appears only at the server, check the return route to giaddr and UDP 67 policy. If the ACK leaves the relay but the client remains unconfigured, check hook permissions and client state.

## Clean up even after a failed step

Exit the container shell. From the host run the following to remove the project, including the captures and network namespaces inside the container.

```sh
docker compose -p dhcprelay-demo down -v
```

Upstream repositories include [dnsmasq](https://thekelleys.org.uk/gitweb/?p=dnsmasq.git), [BusyBox](https://git.busybox.net/busybox/) and [tcpdump](https://github.com/the-tcpdump-group/tcpdump).
