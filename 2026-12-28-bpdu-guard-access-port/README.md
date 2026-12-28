# BPDU Guard on a Linux bridge

Reproduce a real bridge port shutdown and recovery in an isolated Linux network stack. There is no external uplink. Use a disposable Ubuntu environment with root privileges, kernel bridge and veth support, Bash, util-linux, coreutils, iproute2, iputils-ping and tcpdump. The lab uses the installed tools without downloading packages.

## Run

From this directory in Linux, start an interactive shell.

```sh
sudo bash enter.sh
```

Run the commands from walkthrough.sh individually in that shell. For a complete unattended run instead, use the following command from outside the lab.

```sh
sudo bash enter.sh walkthrough.sh
```

Use only the entry script to launch this lab. It creates private network, mount and PID namespaces and mounts temporary storage on /run inside the lab. Exit the shell to tear down the links, named namespaces and temporary capture. The cleanup script prints remaining links and namespaces. Expect only loopback. The namespaces also disappear when the process tree exits. No host bridge, published service or persistent switch configuration is needed.

## Paths

| Endpoint | Link | Receiving switch |
| --- | --- | --- |
| desk / jack, 192.0.2.2/24 | wire | access, guard on |
| peer, 192.0.2.3/24 | eth0 | stable, default policy |

The switch sw owns 192.0.2.1/24. Both links are untagged. The switch runs kernel STP with a short lab forward delay. Jack starts with STP off. The priority of 4096 gives Jack a better root claim so that it sends configuration BPDUs when STP starts.

## Evidence to collect

1. Read the detailed member flags. Confirm access is forwarding with guard on. Check desk to peer and note the source address on wire.
2. Capture inbound STP on access. The first quiet interval should time out. Start the background capture and wait for the listener before enabling STP on jack. Inspect /run/guard.pcap before leaving the shell.
3. Match the Ethernet source to wire and verify the 802.1D configuration BPDU. Check the bridge state on access for disabled even with carrier up. The desk test should fail while peer can still reach sw.
4. Stop STP on jack only in this closed single-link lab. Verify silence and check that access remains disabled. Cycle access, allow listening and learning to finish, then verify forwarding, guard and end-to-end reachability.

The automated run tolerates timeout on the quiet captures and loss on the expected failed probe. Inspect the actual counts and states. If a capture is empty, check the direction, sender priority, carrier and STP settings. If access remains disabled after reset, look for continued ingress. Avoid cycling the whole switch. In production remove any unauthorized bridge and confirm the intended topology before restoring a port.

## Upstream

[Linux bridge implementation](https://github.com/torvalds/linux/tree/master/net/bridge) and [iproute2](https://git.kernel.org/pub/scm/network/iproute2/iproute2.git/)
