# Storm control on a Linux bridge

Test ingress broadcast policing with a small, bounded stream on isolated virtual links. The offered rate is about ten requests per second. The threshold is deliberately low. This is a software forwarding test, not a switch capacity benchmark.

## Requirements

Use a disposable Ubuntu environment with network namespace privileges, Bash, iproute2, nftables, iputils-ping, tcpdump and coreutils. The kernel needs veth, bridge, netdev ingress and nft limit support. Tested on Ubuntu 24.04 under WSL 2. No Docker, external uplink, management address or package download is required when those tools are present.

Upstream [nftables repository](https://git.netfilter.org/nftables/) and [iproute2 repository](https://git.kernel.org/pub/scm/network/iproute2/iproute2.git/).

## Path

| Role | Namespace | Interface | Address |
|---|---|---|---|
| Sender | stormctl-tx | lan paired with p1 | 192.0.2.10/24 |
| Switch | stormctl-sw | br0 joins p1 and p2 | unnumbered |
| Receiver | stormctl-rx | lan paired with p2 | 192.0.2.20/24 |

Run one copy at a time. Keep the lab isolated. Do not add an uplink or run these commands against an existing bridge. Review the files before running as root. Use LF line endings.

## Bring up Switch

From this directory run `sudo bash lab.sh`. The launcher rejects existing lab names, starts a Switch shell and removes the lab namespaces on exit. Run each command separately at the Switch prompt. The file named console defines the port, tx, rx, loadtest and meters functions.

```bash
ip link add br0 type bridge
ip link set br0 up
declare -f port
port tx p1 10
port rx p2 20
bridge link
tx ping -n -c 3 192.0.2.20
tx ip neigh show
bridge fdb show br br0 dynamic
```

Verify both ports forward and the learned Receiver MAC maps to p2. This first exchange warms the neighbor cache.

## Apply once and verify

```bash
cat policy.nft
nft -c -f policy.nft
nft -f policy.nft
nft list chain netdev guard access
```

The netdev ingress hook on p1 counts all Ethernet broadcasts, drops and counts excess broadcasts, then counts survivors. Credit refills continuously at two packets per second up to three packets. Unicast bypasses all three matches. The policy covers all broadcasts including ARP. Do not use these lab thresholds for production.

## Measure under load

Inspect the function first. Start the bounded job and run the next four checks individually within about 18 seconds. For a slower walkthrough, repeat the job after it finishes and use counter deltas for each run.

```bash
declare -f loadtest
loadtest &
meters
rx timeout 5 tcpdump -lnti lan -c 4 'ether broadcast and icmp'
tx ping -n -c 4 -i 0.4 192.0.2.20
meters
wait
meters
ip -br link
```

Broadcast ping can exit with status 1 because hosts ignore broadcast echo. Compare the captured sequence numbers and the three packet counters. After the stream stops, offered should equal dropped plus admitted. The recording measured 180, 140 and 40 respectively with four unicast replies. Timing and unrelated broadcast traffic can change the counts.

## Verify recovery

```bash
meters
tx ping -bnq -c 3 -i 1 -W 1 192.0.2.255
meters
```

Expect three more offers and admissions with no new drops. Check cold neighbor discovery separately before deploying any similar policy.

## Diagnose a wrong attachment

Only in this lab, replace the table with a copy attached to Receiver's ingress. Save existing totals first. The test should leave all counters flat. Restore the original and repeat.

```bash
nft delete table netdev guard
sed 's/p1/p2/' policy.nft | nft -f -
tx ping -bnq -c 8 -i 0.1 -W 1 192.0.2.255
nft list chain netdev guard access
bridge link
nft delete table netdev guard
nft -f policy.nft
tx ping -bnq -c 8 -i 0.1 -W 1 192.0.2.255
nft list chain netdev guard access
tx ping -n -c 3 192.0.2.20
```

## Cleanup

Wait for the bounded probe to finish. Run `exit` in the Switch shell. The launcher deletes Sender, Receiver and Switch. Verify with `ip netns list` in Ubuntu. If the launcher was forcibly terminated, confirm ownership and that no test jobs remain before deleting only the three lab namespaces with `sudo ip netns del NAME`.
