# Keepalived and VRRP gateway failover with real traffic

Use two disposable Alpine gateways to compare a weighted uplink failure with a failure of the VRRP interface. Observe protocol 112 on the receiving gateway, test forwarding to a separate service, and inspect the return to the preferred gateway.

[Keepalived upstream](https://github.com/acassen/keepalived)

## Requirements

Use a disposable Linux Docker environment or Ubuntu under WSL with Docker Engine and a current Compose plugin supporting `interface_name`. Run from this directory in a Linux shell. You need outbound access to the Alpine repositories, NET_ADMIN inside the nodes and kernel support for IPv4 forwarding and masquerading. No ports are published. The two bridges share a host, so this experiment cannot test host redundancy.

Check for overlapping subnets and an existing project named `keepalived-v2-demo` before starting. The lab owns that project name exclusively. Use a fresh shell and arrange cleanup on exit. The final cleanup command can also be run manually.

```sh
trap 'sh cleanup.sh' EXIT
```

## Topology

| Node | lan0 on 10.243.61.0/24 | up0 on 10.243.62.0/24 | Function |
| --- | --- | --- | --- |
| Client | .20 | — | Default via 10.243.61.254 |
| A | .11 | .11 | Priority 150 |
| B | .12 | .12 | Priority 120 |
| Target | — | .20 | HTTP on 203.0.113.77/32 on lo |

The virtual address is outside the bridge allocation pool. Each gateway has a host route via Target and translates Client's source on up0. A new connection can use a different source after failover. VRRP does not synchronize established NAT sessions. Keep the unauthenticated group on a trusted test segment.

## Replay

Run one command at a time. The lab helper uses `docker compose -p keepalived-v2-demo` and passes the remaining arguments to the selected service. The `bg` option uses detached exec. Read logs on the node where each process runs. If you repeat a test, start with fresh containers.

### Build the two segments

```sh
docker compose -p keepalived-v2-demo version
```

```sh
ls -1
```

```sh
docker compose -p keepalived-v2-demo config --services
```

The two bridges and four containers are ephemeral. Check the running service list before continuing.

```sh
sh lab.sh up
```

```sh
sh lab.sh list
```

### Install and inspect the tools

Install packages before changing the client route. Quiet installs return without normal progress output. Stop on any command error.

```sh
sh lab.sh a apk add -q --no-cache keepalived iproute2 tcpdump iptables
```

```sh
sh lab.sh b apk add -q --no-cache keepalived iproute2 tcpdump iptables
```

```sh
sh lab.sh client apk add -q --no-cache iproute2 iputils curl
```

```sh
sh lab.sh target apk add -q --no-cache busybox-extras
```

```sh
sh lab.sh a ip -br -4 addr
```

```sh
sh lab.sh b sysctl net.ipv4.ip_forward
```

### Build a routed service path

Create the target service. The returned word comes from the document written here.

```sh
sh lab.sh target ip addr add 203.0.113.77/32 dev lo
```

```sh
sh lab.sh target sh -c 'echo forwarded > /tmp/index.html'
```

```sh
sh lab.sh target httpd -h /tmp
```

Route the loopback through the transit node. Both gateways need their own route and translation rule.

```sh
sh lab.sh a ip route replace 203.0.113.77/32 via 10.243.62.20
```

```sh
sh lab.sh b ip route replace 203.0.113.77/32 via 10.243.62.20
```

```sh
sh lab.sh a iptables -t nat -A POSTROUTING -s 10.243.61.20 -o up0 -j MASQUERADE
```

```sh
sh lab.sh b iptables -t nat -A POSTROUTING -s 10.243.61.20 -o up0 -j MASQUERADE
```

```sh
sh lab.sh client ip route replace default via 10.243.61.254
```

### Read keepalived.conf in order

Copy each read-only source with non-executable permissions. Reinstall if you change a source. Check diagnostics even if the exit code is zero.

```sh
sh lab.sh a install -D -m 644 /tmp/source.conf /etc/keepalived/keepalived.conf
```

```sh
sh lab.sh b install -D -m 644 /tmp/source.conf /etc/keepalived/keepalived.conf
```

```sh
sh lab.sh a cat /etc/keepalived/keepalived.conf
```

```sh
sh lab.sh b grep -E 'router_id|priority|weight' /etc/keepalived/keepalived.conf
```

```sh
sh lab.sh a keepalived -t
```

```sh
sh lab.sh b keepalived -t
```

### Election and wire evidence

Start A, wait five seconds, then start B. Allow another five seconds before checking ownership. Use Ctrl+C if a capture sees no advertisements.

```sh
sh lab.sh bg a sh -c 'keepalived -n -l -D > /tmp/log 2>&1'
```

```sh
sh lab.sh bg b sh -c 'keepalived -n -l -D > /tmp/log 2>&1'
```

```sh
sh lab.sh a ip -br -4 addr show dev lan0
```

```sh
sh lab.sh b ip -br -4 addr show dev lan0
```

```sh
sh lab.sh b tcpdump -nt -i lan0 -c 2 ip proto 112
```

### Prove the forwarding path

```sh
sh lab.sh client ip route get 203.0.113.77
```

```sh
sh lab.sh client curl -fsS -m 3 http://203.0.113.77
```

```sh
sh lab.sh client ip neigh show 10.243.61.254
```

```sh
sh lab.sh a iptables -t nat -vnL POSTROUTING
```

### Weighted uplink failure

Run the probe, capture and interface change promptly, within the 20 second probe window. Wait two seconds after starting the capture before dropping up0.

```sh
sh lab.sh bg client sh -c 'ping -D -i 0.2 -c 100 203.0.113.77 > /tmp/wan'
```

```sh
sh lab.sh bg b sh -c 'tcpdump -lnni lan0 -c 12 ip proto 112 > /tmp/wire 2>&1'
```

```sh
sh lab.sh a ip link set up0 down
```

```sh
sh lab.sh a grep 'effective priority' /tmp/log
```

Wait at least five seconds after the flap for B to take over.

```sh
sh lab.sh b ip -br -4 addr show dev lan0
```

Wait for twelve advertisements. Look for 150, then 90, then 120 from B.

```sh
sh lab.sh b grep 'Advertisement' /tmp/wire | cut -d, -f1-4
```

Wait until the 100 probes finish. The report compares adjacent successful sequences, assuming ordered replies. A gap includes one probe interval. The final totals also count losses at the edges.

```sh
sh lab.sh client cat /tmp/wan | awk -f gap.awk
```

```sh
sh lab.sh client ip neigh show 10.243.61.254
```

```sh
sh lab.sh client curl -fsS -m 3 http://203.0.113.77
```

### Preemption and a missing route

```sh
sh lab.sh a ip link set up0 up
```

Allow five seconds for A to preempt. A missing host route can leave the owner unable to reach the service. Restore it explicitly.

```sh
sh lab.sh a grep 'effective priority' /tmp/log
```

```sh
sh lab.sh a ip -br -4 addr show dev lan0
```

```sh
sh lab.sh a ip route show exact 203.0.113.77/32
```

```sh
sh lab.sh a ip route replace 203.0.113.77/32 via 10.243.62.20
```

```sh
sh lab.sh client curl -fsS -m 3 http://203.0.113.77
```

### Client-facing link failure

Start the second probe run, wait two seconds and drop lan0. This forces FAULT on A. A local priority-zero log entry does not prove delivery.

```sh
sh lab.sh bg client sh -c 'ping -D -i 0.2 -c 100 203.0.113.77 > /tmp/lan'
```

```sh
sh lab.sh a ip link set lan0 down
```

```sh
sh lab.sh a grep -E 'lan0 down|FAULT|sent 0' /tmp/log
```

Wait five seconds for B, then check its address and advertisements.

```sh
sh lab.sh b ip -br -4 addr show dev lan0
```

```sh
sh lab.sh b tcpdump -nt -i lan0 -c 2 ip proto 112
```

Wait for the full probe run before reading the report.

```sh
sh lab.sh client cat /tmp/lan | awk -f gap.awk
```

```sh
sh lab.sh client curl -fsS -m 3 http://203.0.113.77
```

### Restore and troubleshoot

```sh
sh lab.sh a ip link set lan0 up
```

Allow five seconds after link restoration. Confirm the transition on A, a fresh request, and B returning to backup.

```sh
sh lab.sh a grep -E 'lan0 up|Entering|timeout' /tmp/log | tail -4
```

```sh
sh lab.sh client curl -fsS -m 3 http://203.0.113.77
```

```sh
sh lab.sh b grep 'Entering' /tmp/log | tail -5
```

### Production rollout

```sh
cat rollout.txt
```

## Troubleshooting

If both gateways own the address, compare the VRID, version, segment, advertisement interval and packet delivery at both interfaces. If neither promotes, inspect the interface flags and `/tmp/log`. If the VIP works but the service fails, check the neighbor entry, forwarding switch, host route, translation counters and Target listener in that order.

## Cleanup

Exit the disposable shell to invoke the trap or run the following command.

```sh
sh cleanup.sh
```

The script removes this Compose project and its volumes, then lists matching resources. It leaves the shared Alpine image in place.
