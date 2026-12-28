# Spanning tree loop prevention and link failover

Run classic 802.1D in three Linux software bridges. Compare the tree with a continuous Red to Blue flow during a carrier failure and restoration.

```text
                    core (4096)
                  10 /       \ 10
                    /         \
Red -------- west ----- 30 ----- east -------- Blue
192.0.2.11   (8192)             (12288)        192.0.2.22
```

## Prerequisites

Use a disposable Linux environment or Ubuntu 24.04 under WSL 2 with kernel bridge and veth support. You need root for namespaces, mounts, bridge configuration and capture. Install Bash, util-linux, coreutils, iproute2, iputils-ping, awk and tcpdump if missing. The lab uses the kernel STP implementation. An external STP helper can change that behavior. These short timers are for this triangle only.

Review [the lab functions](stp-v2-demo.rc). Work in a clean copy of this directory with LF line endings. Start from a root shell there. Never source this file in the host shell. The following command creates private network, PID and mount namespaces. The interactive shell runs as PID 1 and mounts a local sysfs view. All three bridges share that network namespace. Each endpoint gets a separate network namespace.

```bash
unshare -npf --kill-child --mount-proc bash --rcfile stp-v2-demo.rc -i
```

## Build

Run each line separately at the stp prompt. Stop on errors. The initial link list must show only loopback. The switch arguments are name, decimal priority and address suffix. Span takes two names and the cost at each end. Host takes the host name, attachment bridge and address suffix.

```bash
ip -br link
type switch
switch core 4096 1
switch west 8192 2
switch east 12288 3
ip -d link show core
type span
type port
span core west 10
span core east 10
span west east 30
type host
host red west 11
host blue east 22
sender ip -br address
```

Allow at least 15 seconds after the last attachment. The timers in the file are in hundredths of a second. The hello interval is 2 seconds, max age 10 and forward delay 6. The access ports also transition through listening and learning.

## Validate

```bash
roots
ports
tcpdump -nn -v -i east-west -c 1 stp
sender ping -c 4 192.0.2.22
learned
```

Core should be root. Compare the identifiers in hexadecimal. West and East pay 10 each. West wins the designated role on the bottom link by bridge ID. East blocks data on east-west but can still receive BPDUs there. Red should appear on east-core and Blue on blue. The helpers read /sys/class/net/BRIDGE/bridge, /sys/class/net/PORT/brport and dynamic bridge FDB entries.

## Measure both transitions

Run probe once. Allow several seconds for replies. Run observe immediately after each link change. Its times are relative to the start of sampling. TC is the local topology change flag. Port states 0 through 4 mean disabled, listening, learning, forwarding and blocking respectively.

```bash
type probe
probe
tail -4 probe.log
tcpdump -nn -i east-core -c 2 icmp
ip link set core-east down
observe
roots
ports
gaps
tail -3 probe.log
tcpdump -nn -i east-west -c 2 icmp
learned
ip link set core-east up
observe
ports
learned
gaps
finish
```

After the cut, East should reach Core at cost 40 via West and learn Red on east-west. After restoration check for cost 10 and Red on east-core again. A stale entry may remain visible while a port blocks. Compare the FDB with packet captures. The gaps helper assumes ordered replies without sequence wrap and reports elapsed time between successful replies. Delay, neighbor resolution and scheduling affect the results. Use short runs. Finish prints totals and deletes probe.log. Copy it before finish if you need the raw timestamps.

## Troubleshooting and teardown

```bash
roots
bridge -d link show dev east-west
ip -s link show east-core
cat /sys/class/net/core/bridge/priority
cat /sys/class/net/east/bridge/topology_change
exit
```

If capture stalls, interrupt it with Ctrl+C and check the selected interface, bridge state and carrier. Compare priorities and BPDU reception if roots disagree. If the expected path forwards but replies fail, check both access links, filtering and neighbor tables. Exit ends the private namespace and its processes even during an incomplete run. If interrupted before finish, inspect any remaining probe.log in your working directory.

Upstream sources include the [Linux bridge implementation](https://github.com/torvalds/linux/tree/master/net/bridge) and [iproute2](https://git.kernel.org/pub/scm/network/iproute2/iproute2.git/).
