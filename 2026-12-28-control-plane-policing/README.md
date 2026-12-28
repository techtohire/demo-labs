# Control plane policing on a Linux router

Compare local IPv4 echo requests with simultaneous requests forwarded to a second subnet. Router uses the nftables input hook as a software model of local delivery. This does not emulate an ASIC punt queue or measure CPU protection.

## Requirements

Use an isolated Linux Docker Engine with Compose, Bash, nsenter, iproute2, sysctl, iputils ping and nftables with kernel limit support. Run in a root shell on the Docker host. Use the same directory for all commands. Cache alpine:3.22 first. The exercise needs no internet connection after that. Do not run if the copp-demo project, container names or copp-demo-net already exist.

[Upstream nftables source](https://git.netfilter.org/nftables/) and [Docker Compose](https://github.com/docker/compose).

## Path

| Role | Interface | Address |
|---|---|---|
| Source | edge | 198.18.2.2/24 |
| Router | west | 198.18.2.1/24 |
| Router | east | 198.18.3.1/24 |
| Sink | edge | 198.18.3.2/24 |

Only Router has an extra internal Docker bridge attachment. Both endpoints start without a network. The lab helper creates point-to-point veth pairs in the three network namespaces. It uses host tools with only the network namespace switched. No host routes or port mappings are required.

## Run in a dedicated Bash session

The exit trap cleans up on shell exit. Run each command separately. If a link fails, clean up and start again.

```bash
set -e
trap 'bash cleanup.sh' EXIT
docker compose -p copp-demo up -d --pull never
bash lab left
bash lab right
bash lab source ip route get 198.18.3.2
bash lab sink ip route get 198.18.2.2
bash lab router sysctl net.ipv4.ip_forward
bash lab router nft -f observe.nft
bash lab pair
bash lab router nft list table ip copp
```

Pair sends two concurrent, bounded streams from Source. Each requests 100 echoes at 40 ms intervals. Identify each summary by destination because completion order varies. Observe counts local hits without jumping into the meter. Both verdict counters should stay empty.

```bash
bash lab router nft -c -f policy.nft
bash lab router nft -f policy.nft
bash lab pair
bash lab router nft list table ip copp
```

Each load replaces only the dedicated ip copp table and resets counters. Check that admitted plus dropped equals the local requests and compare admissions to replies. The meter shares five packets per second and three packets of burst capacity across matching sources. Exact totals depend on scheduling. Compare forward requests, return replies and received transit probes to the baseline. Check both endpoint routes and forwarding if transit fails.

## Monitoring regression and rollback

```bash
bash lab source ping -q -c 10 -i 0.4 -W 1 198.18.2.1
bash lab router nft -f tight.nft
bash lab source ping -q -c 10 -i 0.4 -W 1 198.18.2.1
bash lab router nft list chain ip copp meter_echo
bash lab router nft -f policy.nft
bash lab source ping -q -c 10 -i 0.4 -W 1 198.18.2.1
bash lab router nft list table ip copp
exit
```

The strict case reduces both rate and burst to one. Check for input drops at the monitoring cadence and verify restored admissions after rollback. For manual teardown run `bash cleanup.sh`. Removing the namespaces also removes their links and firewall state. These example thresholds apply only to this lab.
