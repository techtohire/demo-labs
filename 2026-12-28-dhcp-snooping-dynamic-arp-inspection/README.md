# DHCP snooping and Dynamic ARP Inspection on a Linux bridge

A switch can reject address offers on the wrong cable. It can also check who is allowed to claim an address. This lab builds both checks with Linux traffic control and a small Python watcher. Every count comes from the running kernel.

Dynamic Host Configuration Protocol (DHCP) gives a device its network settings. Address Resolution Protocol (ARP) finds the local device label for a network address. Dynamic ARP Inspection checks the claimed pair. A lease gives a client use of an address for a set time.

## Before you start

Use a disposable Linux system you control with Docker, internet access for package downloads, Linux network spaces, virtual links, bridge support and the flower traffic filter. The container runs with broad privileges. Review the files first. Keep this off shared systems and never attach a real network to the lab bridge. Run the commands from this folder with a Linux shell. Keep the scripts in Linux line ending format. Docker can download the Python image on first use.

| Device | Switch end | Job |
| --- | --- | --- |
| Server | p1 | Trusted address service at 10.77.0.1 |
| Client | p2 | Asks for a lease and receives 10.77.0.20 |
| Test | p3 | Second service at 10.77.0.9 offers 10.77.0.99 |

Each device has a separate network space. Its link is called lan. The switch is called sw. Only the container's separate Docker connection reaches the package store. The lab has no web interface or published ports.

## Run the checks

Use `sh run.sh` for the full walk-through. It prints each command, waits for it to finish and cleans up on exit. A failed ping during the missing permission test is expected. Run `sh cleanup.sh` from the host if interrupted by a machine shutdown. The cleanup checks names and labels. It leaves the reusable Python image in place.

For manual use, run `sh start.sh` here, then `docker exec -it dhcpdai-demo-switch sh`. Inside that shell, run the commands below one at a time. Exit that shell and run `sh cleanup.sh` on the host when done.

### Install the tools

apk = Alpine package manager   /   no-cache skips saved downloads

```sh
apk add --no-cache iproute2 dnsmasq tcpdump
```

### Connect three links

veth = a virtual cable   /   UP means the link is on

```sh
sh links.sh
```

### Check the server end

-n selects a network space   /   -br gives a short view

```sh
ip -n server -br -4 addr show
```

### Read the two safety rules

UDP = User Datagram Protocol, a way to carry short messages

ingress = coming in   /   pref = order   /   src_port = sending port

```sh
sed -n '3,6p' guard.sh
```

### Start the checks

ingress = coming in   /   pref = rule order, lowest first

```sh
sh guard.sh
```

### Check the client port

flower matches packet fields   /   drop stops a packet

```sh
tc filter show dev p2 ingress | grep -E 'handle|src_port|action order'
```

### Check the trusted port

Count lines of incoming filter output

```sh
tc filter show dev p1 ingress | wc -l
```

### Start the approved server

Range = addresses available   /   lease = time allowed

```sh
sh serve.sh server | grep 'DHCP, IP range'
```

### Ask for an address

Discover = ask everyone   /   Select = request an offer

```sh
sh lease.sh
```

### Read the server conversation

Offer = proposed address   /   ACK = acknowledgement, or yes

```sh
grep -E 'DHCP(DISCOVER|OFFER|REQUEST|ACK)' /tmp/server.log | cut -d ']' -f2
```

### Read the learned binding

Binding = address pair, client port and time allowed

```sh
cat /tmp/record
```

### Verify the live permission

src_mac = sending device   /   arp_sip = claimed network address

arp_sha = sender label inside the claim

```sh
tc filter show dev p2 ingress pref 20 | grep -E 'src_mac|arp_sip|arp_sha|action order'
```

### Test the normal path

-c 2 asks twice   /   -W 1 waits one second for a reply

seq = order   /   ttl = remaining hops   /   ms = thousandths of a second

```sh
ip netns exec client ping -c 2 -W 1 10.77.0.1
```

### Start a second address server

Test   /   p3   /   no permission to offer addresses

```sh
sh serve.sh test | grep 'DHCP, IP range'
```

### Count offers before the test

-s shows counts   /   pref 10 selects the server rule

```sh
tc -s filter show dev p3 ingress pref 10 | grep -E 'action order|Sent '
```

### Give both servers a chance

Client   /   a fresh request on lan

```sh
sh lease.sh
```

### Find the competing offer

Read the Test log   /   one line per offer

DHCPOFFER = a proposed address

```sh
grep DHCPOFFER /tmp/test.log | cut -d ']' -f2
```

### Measure the blocked offer

p3   /   incoming server replies   /   rule 10

```sh
tc -s filter show dev p3 ingress pref 10 | grep -E 'action order|Sent '
```

### Stop the second service

PID = process identifier, the number for one running program

```sh
kill "$(cat /tmp/test.pid)" && echo "Stop request sent to the Test service"
```

### Check the claim counter

p3   /   unmatched claims   /   rule 30

```sh
tc -s filter show dev p3 ingress pref 30 | grep -E 'action order|Sent '
```

### Create a duplicate in the lab

Test   /   second address on lan   /   isolated link only

```sh
ip -n test addr add 10.77.0.20/24 dev lan
```

### Make Server ask again

Neighbor list = recently learned local address pairs

```sh
ip -n server neigh flush dev lan
```

### Listen on the Test link

-i chooses the link   /   -c 2 stops after two packets

arp host limits the trace to the client address

```sh
ip netns exec test tcpdump -t -nn -l -i lan -c 2 arp host 10.77.0.20 >/tmp/claims 2>/tmp/listen &
```

### Ask from Server

Server   /   one echo request to the client address

```sh
ip netns exec server ping -c 1 -W 1 10.77.0.20
```

### See the conflicting reply

who-has = question   /   is-at = answer

```sh
cat /tmp/claims
```

### Check for the blocked reply

p3   /   rule 30   /   compare with zero

```sh
tc -s filter show dev p3 ingress pref 30 | grep -E 'action order|Sent '
```

### Check the allowed side

p2   /   rule 20   /   matching claims

```sh
tc -s filter show dev p2 ingress pref 20 | grep -E 'action order|Sent '
```

### See which device won

lladdr = local link address   /   read the final pair

```sh
ip -n server neigh show dev lan
```

### Remove the learned permission

del removes one rule   /   p2 only

```sh
tc filter del dev p2 ingress protocol arp pref 20
```

### Clear the client memory

Client   /   forget the previous answer for Server

```sh
ip -n client neigh flush dev lan
```

### Try the same path again

Client   /   one attempt   /   one second

```sh
ip netns exec client ping -c 1 -W 1 10.77.0.1
```

### Find the fallback drops

Client   /   p2   /   rule 30

```sh
tc -s filter show dev p2 ingress pref 30 | grep -E 'action order|Sent '
```

### Learn again

Client   /   ask for a fresh confirmation

```sh
sh lease.sh
```

### Prove recovery

Client   /   repeat the failed test

```sh
ip netns exec client ping -c 1 -W 1 10.77.0.1
```

### Review before a rollout

Read the checklist from the lab folder

```sh
cat rollout.txt
```

## What to compare

* Match the approved confirmation in /tmp/server.log to /tmp/record and rule 20 on p2. The file is a history. Check the rule to see what is active.
* Compare rule 10 on p3 before and after the second request. Match the increase with the offer in /tmp/test.log.
* The duplicate address makes Test answer a real lookup. Compare /tmp/claims with rule 30 on p3 and Server's neighbor entry. The correct local label ends in 02.
* Removing rule 20 blocks even Client's own address questions. A new confirmation restores the exception. If no lease arrives, check the trusted cable, server log and bridge membership. If learning fails, check /tmp/record for errors and confirm the kernel supports the filter.

## Limits

This teaching example handles one known client on one fixed port and one direct server. It reads version four Internet Protocol packets on an untagged link. It trusts p1, blocks server traffic from User Datagram Protocol port 67 on p2 and p3, and blocks all unmatched ARP on both ports. It checks the outer sender label and both sender fields inside ARP on p2. The watcher removes permission when time runs out. The one-shot client does not renew automatically. No relay, early release handling, persistent database, rate limit or protection for ordinary data packets is included. Test the supported switch features on your own equipment before rollout.

## Upstream projects

[Linux network tools](https://git.kernel.org/pub/scm/network/iproute2/iproute2.git/) · [dnsmasq](https://thekelleys.org.uk/gitweb/?p=dnsmasq.git) · [BusyBox](https://git.busybox.net/busybox/) · [tcpdump](https://github.com/the-tcpdump-group/tcpdump)
