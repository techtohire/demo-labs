# Spanning tree loop prevention and link failover

Two Linux bridges (software switches) join two hosts (test computers). Spanning Tree Protocol keeps a spare cable from making a loop. The switch with the lowest name tag wins and becomes the starting switch, called the root. A path's cost is its price. Lower wins.

    Red ─── West ── west1 ───────── east1 ── East ─── Blue
             └───── west2 ───────── east2 ───┘
    10.7.0.1/24                                  10.7.0.2/24

West has priority 4096. East has priority 8192. East prefers cable one at cost 10 over cable two at cost 20. The numbers are settings. Use the reports below to check the actual winner and path.

## Before starting

Use a disposable Linux lab with Docker and support for bridges and network namespaces (separate network spaces). On Windows, run these commands in Ubuntu under Windows Subsystem for Linux. Open this folder first. Keep Linux line endings. Use only trusted scripts. The container runs with broad privileges to make the network spaces. It can read the current folder. Do not use a folder with secrets. Check that the names below are free. Use a separate lab machine if you are unsure.

Run one line at a time. Docker may download Alpine on first use. The setup network lets the package tool reach the internet. Neither host uses it. No ports are published.

```sh
docker --version
docker image ls alpine:3.22
docker network create stp-demo-net
sh lab start
sh lab apk add --no-cache iproute2 bridge-utils iputils tcpdump
sh lab sed -n '3,8p' build.sh
sh lab sed -n '9,15p' build.sh
sh lab sh build.sh
```

The lab helper starts Alpine or runs one command in it. The folder appears as /lab. The build file turns on protection before connecting both cables. Let the switches settle for at least 12 seconds. The lab uses short waits for teaching. Keep real network settings separate.

## Check the path

```sh
sh lab ip netns list
sh lab sh read root west
sh lab sh read root east
sh lab sh read ports
sh lab sh listen
sh lab sh read times
sh lab sh read ping 4
```

Compare the two root tags. Look for blocking at one end of the spare cable. The listen file uses tcpdump to read two real switch messages there. If it waits, check that spanning tree is on and that both switches are connected. The read file selects fields from live bridge reports or prints replies from Red.

## Break and repair

```sh
sh lab sh change down
sh lab cat /tmp/down
sh lab sh read root east
sh lab sh read ping 5
sh lab sh change up
sh lab cat /tmp/up
sh lab sh read ports
sh lab sh read ping 4
sh lab cat checklist
```

Each change starts 20 ping requests, waits two seconds, then runs ip link set east1 down or up. It samples both ports roughly once a second. Watch for listening, learning and forwarding. Missing reply numbers show the gap. Totals vary. Test the repair too. If replies stay missing, check both hosts and look for old address entries with `sh lab sh read learned`. To see the original switch report, run `sh lab brctl showstp east`.

## Clean up even after a failed step

Only remove items you made. Removing the container also removes its temporary files and devices.

```sh
docker rm -f stp-demo-lab
docker network rm stp-demo-net
```

Upstream [Linux bridge code](https://github.com/torvalds/linux/tree/master/net/bridge) and [iproute2 network tools](https://github.com/iproute2/iproute2).
