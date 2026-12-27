# Health-checked anycast failover with ExaBGP and FRRouting

Two HTTP servers own **203.0.113.80/32** on loopback. The client always requests
http://203.0.113.80:8080/health. Its response identifies the answering server.

## Topology

| Link | FRR edge, AS 65000 | Other endpoint | Role |
| --- | --- | --- | --- |
| br-client | 10.77.0.2/29 | 10.77.0.3/29 | Client with a default route |
| br-a | 10.77.1.2/29 | 10.77.1.3/29 | Node A, AS 65001 |
| br-b | 10.77.2.2/29 | 10.77.2.3/29 | Node B, AS 65002 |

The client uses the FRR image with its routing daemons off. Each server runs
Python, ExaBGP 4.2.25 and a checker started by ExaBGP. The edge accepts only
the service /32, denies outbound prefixes, compares router IDs and installs
one best path. With both nodes healthy the lower router ID favors A.

## Requirements

Use a Linux Docker Engine and Compose v2 or newer, Bash, iproute2, nsenter
(util-linux), and root or sudo for network namespaces. On WSL2 run Docker
Engine inside the same Ubuntu distribution as the shell. Docker Desktop and
remote daemons put the PIDs in a different environment. Use a trusted lab
host. The edge has SYS_ADMIN for FRR and all four containers have NET_ADMIN.

The image build needs registry, Alpine and PyPI access. Runtime uses no host
ports. Compose starts the containers with network_mode set to none. wire.sh
creates three isolated Linux bridges inside the edge namespace, each with
a veth pair to one endpoint. The lab creates no Docker networks or named
volumes. Keep the project name reserved for this lab.

## Start from a fresh checkout

Run these commands from this directory in one Bash shell. Check that the
project is unused before starting. If the first three commands list existing
resources, resolve the project name collision before proceeding.

```bash
docker ps -a --filter label=com.docker.compose.project=exabgp-anycast-demo
docker network ls --filter label=com.docker.compose.project=exabgp-anycast-demo
docker volume ls --filter label=com.docker.compose.project=exabgp-anycast-demo
docker pull quay.io/frrouting/frr:10.7.1
docker build -t exabgp-anycast-demo:local .
source tools.sh
boot
```

Run boot once. It starts the four containers, wires the links, assigns the
shared /32 to lo on each node, starts HTTP, then starts FRR and ExaBGP.
Allow the sessions to converge. If a peer is still Active, repeat peers
after a few seconds. Continue when each peer shows one received prefix.

```bash
dc ps
run a ip -br -4 addr
run b ip -br -4 addr
peers
states
checks a
checks b
run client ip route get "$vip"
bgp
rib
fib
requests
```

Expect two BGP paths, an installed route via 10.77.1.3 on br-a and repeated
`node-a  HTTP OK` responses. The commands bgp, rib and fib query bgpd,
zebra and the edge Linux kernel respectively. Inspect tools.sh for the
underlying docker exec and vtysh commands.

## Failover and recovery

```bash
measure
run a grep -B4 withdraw /tmp/check.log
states
peers
bgp
rib
fib
requests
```

measure stops only A's HTTP process and polls the kernel route. Its elapsed
time includes command and polling overhead. After two failed probes A
withdraws the prefix while its session remains Established. A now shows
zero received prefixes on the edge, B shows one and the client gets
`node-b  HTTP OK` via 10.77.2.3. Existing TCP state does not migrate.

```bash
http_up a
sleep 6
checks a
bgp
fib
request
```

Three consecutive successful probes trigger re-announcement. Look for both
paths and node A serving again. check.py probes once per second after each
check with a 0.5 second timeout, writes flushed text commands on stdout and
records transitions in /tmp/check.log. API acknowledgments are disabled.

## Reproduce the faults

Run one case at a time, starting with two healthy nodes. Wait for both
paths to return before proceeding to the next case.

1. **Wrong AS on the edge.** The session to B drops even though ping works.

```bash
set_as_b 65099
sleep 4
peers
run edge ping -c 2 10.77.2.3
edge 'show running-config' | grep remote-as
grep local-as b.conf
set_as_b 65002
sleep 10
peers
```

2. **Wrong probe port.** A healthy HTTP server loses its route because the
checker probes 8081. Compare the log with the listening socket.

```bash
run a touch /tmp/wrong-port
sleep 4
checks a
run a ss -lnt
run a curl -sS "$url"
bgp
run a rm /tmp/wrong-port
sleep 6
fib
```

3. **Stalled checker.** Suspend A's checker before stopping the service.
A stale route still attracts the client's connection. Resume the checker
to withdraw the path, then restore HTTP.

```bash
signal_check STOP
http_stop a
run a ps -eo pid,stat,args | grep '[c]heck.py'
fib
request || echo 'Request failed as expected'
signal_check CONT
sleep 4
fib
request
http_up a
sleep 6
bgp
request
```

In production supervise the checker and withdraw on loss of health
information. Plan for surviving capacity and client retries. Test your own
failure and recovery thresholds before using them with production traffic.

## Cleanup

Run this even after an interrupted test. Removing the containers also
removes their bridges, veth links and logs. The cached images remain.
The last three commands should print no IDs.

```bash
docker compose -p exabgp-anycast-demo down -v --remove-orphans
docker ps -aq --filter label=lab=exabgp-anycast-demo
docker network ls -q --filter label=lab=exabgp-anycast-demo
docker volume ls -q --filter label=lab=exabgp-anycast-demo
```

See [ExaBGP](https://github.com/Exa-Networks/exabgp) and
[FRRouting](https://frrouting.org/) for upstream projects.
