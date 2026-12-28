# Push and check a Linux router change with Salt

Use Salt to give one server a preferred path. Check the route, try real traffic, turn off one link and recover. The master sends jobs. The minion runs on the router and carries them out. This lab uses the command line throughout.

## Before you start

Use a disposable Linux lab with a local Docker Engine. The recorded lab used Ubuntu 24.04 under Windows Subsystem for Linux, Docker Compose v5.7.0 and Alpine Linux 3.22. Use a root shell in that Linux environment, in this folder. Do not use a remote Docker server or the Docker Desktop engine. The wiring helper needs to see the same Linux processes as Docker. It uses the Linux tools ip and nsenter to put each end of a virtual cable directly inside a lab container.

Check that no existing project uses the name salt-demo, the salt-demo-* container names, or the networks below. Stop if they overlap. The master and router need internet access for Alpine packages. If Alpine is missing, pull it with `docker pull alpine:3.22` first. No host ports are published.

| Link | One end | Other end |
| --- | --- | --- |
| Control, salt-demo-net | master | router, on 10.193.10.0/24 |
| office0 | client 10.193.11.10 | router 10.193.11.2 |
| main0 | router 10.193.12.2 | server 10.193.12.10 |
| spare0 | router 10.193.13.2 | server 10.193.13.10 |

The server also owns 192.0.2.80 on its internal loopback interface. Replies use spare0 throughout. We change the path taken by requests. This tests local link loss, not a failure beyond a link that stays up.

Run one command at a time. If a step fails, use the cleanup command at the end before starting again. This is an isolated practice setup. It replaces a fresh container's minion settings and adds routes to the running router only.

## Check and start the lab

### Check Docker Compose

```sh
docker compose -p salt-demo version
```

### Check the Linux image

```sh
docker image ls alpine:3.22
```

### Read the lab plan

```sh
docker compose -p salt-demo config --services
```

Check that master, router, client and server are all listed. The order may vary.

### Start four containers

```sh
docker compose -p salt-demo up -d --quiet-pull
```

## Install and register Salt

### Install the master

```sh
docker exec salt-demo-master apk add -q salt-master
```

Quiet installs can finish without printing anything. Check the version next.

### Check the master software

```sh
docker exec salt-demo-master salt-master --version
```

### Install the minion

```sh
docker exec salt-demo-router apk add -q salt-minion iproute2
```

### Check the minion software

```sh
docker exec salt-demo-router salt-minion --version
```

### Point the minion at the master

```sh
docker exec salt-demo-router sh -c 'printf "master: master\nid: router\n" > /etc/salt/minion'
```

### Read the two settings

```sh
docker exec salt-demo-router cat /etc/salt/minion
```

### Start the master

```sh
docker exec salt-demo-master salt-master -d
```

### Start the minion

```sh
docker exec salt-demo-router salt-minion -d
```

Give the minion a few seconds to contact the master.

### Find the pending request

```sh
docker exec salt-demo-master salt-key -L
```

Look for router under Unaccepted Keys. If missing, check the master name and the two programs before continuing.

### Read the router fingerprint

```sh
docker exec salt-demo-router salt-call --local key.finger
```

### Compare the offered key

```sh
docker exec salt-demo-master salt-key -f router
```

Compare the entire public key fingerprint with the previous step. Stop if they differ. Only approve a single matching router.

### Approve just the router

```sh
docker exec salt-demo-master salt-key -a router -y
```

Wait about 20 seconds for the minion to reconnect. The next check should return True. If it times out, check the key list and retry the check.

### Test the control path

```sh
docker exec salt-demo-master salt --no-color router test.ping
```

This checks Salt. It does not test the path from the client to the server.

## Wire the three links

### Connect the client

```sh
sh wire.sh office
```

### Connect the main link

```sh
sh wire.sh main
```

### Connect the spare link

```sh
sh wire.sh spare
```

### Check forwarding

```sh
docker exec salt-demo-router cat /proc/sys/net/ipv4/ip_forward
```

Expect 1. This means the router can pass packets between interfaces.

## Set up the starting routes

### Give the server one address

```sh
docker exec salt-demo-server ip addr add 192.0.2.80/32 dev lo
```

### Plan the reply

```sh
docker exec salt-demo-server ip route add 10.193.11.0/24 via 10.193.13.2
```

### Point the client at the router

```sh
docker exec salt-demo-client ip route add 192.0.2.80/32 via 10.193.11.2
```

### Set a working spare path

```sh
docker exec salt-demo-router ip route add 192.0.2.80/32 via 10.193.13.10 metric 90
```

### Ask Linux which path wins

```sh
docker exec salt-demo-router ip route get 192.0.2.80 from 10.193.11.10 iif office0
```

Look for spare0. The next command should get three replies.

### Send the first three tests

```sh
docker exec salt-demo-client ping -c 3 -W 1 192.0.2.80
```

## Preview and apply the rule

### Read the Salt rule

```sh
cat states/prefer.sls
```

The rule adds a route with preference 10. The existing route has preference 90. The smaller number wins for these two routes. The unless check skips the command if the matching route is already present. This text check expects the iproute2 output used in this lab.

### Preview without changing

```sh
docker exec salt-demo-master salt --no-color router state.apply prefer test=True
```

A test result of None with a comment saying the command would run is a preview. The route list should still show only spare0.

### Check the preview against Linux

```sh
docker exec salt-demo-router ip route show 192.0.2.80/32
```

### Push the preferred route

```sh
docker exec salt-demo-master salt --no-color router state.apply prefer
```

Check for one change and zero failures. If it fails, check the main interface and the address of the next stop.

## Verify the route and traffic

### Read back through Salt

```sh
docker exec salt-demo-master salt --no-color router cmd.run 'ip route show 192.0.2.80/32'
```

Look for both paths. The next lookup should choose main0.

### Check the forwarding choice

```sh
docker exec salt-demo-router ip route get 192.0.2.80 from 10.193.11.10 iif office0
```

### Count traffic before the test

```sh
docker exec salt-demo-router cat /sys/class/net/main0/statistics/tx_packets
```

Note this count and compare it after the ping. Other traffic may also raise it.

### Try the preferred path

```sh
docker exec salt-demo-client ping -c 3 -W 1 192.0.2.80
```

### Compare the packet count

```sh
docker exec salt-demo-router cat /sys/class/net/main0/statistics/tx_packets
```

### Run the same rule twice

```sh
docker exec salt-demo-master salt --no-color router state.apply prefer
```

The unless check should skip the add. If it attempts another change, compare the exact printed route with the search text.

## Fail over to the spare path

### Break the main link

```sh
docker exec salt-demo-router ip link set main0 down
```

Turning off main0 removes its route. Salt stays connected through a separate network.

### Check the remaining route

```sh
docker exec salt-demo-master salt --no-color router cmd.run 'ip route show 192.0.2.80/32'
```

### Verify failover

```sh
docker exec salt-demo-router ip route get 192.0.2.80 from 10.193.11.10 iif office0
```

### Test traffic during the fault

```sh
docker exec salt-demo-client ping -c 3 -W 1 192.0.2.80
```

Expect three replies over the spare path. This sample does not measure loss at the instant of failure.

## Recover the preferred route

### Bring the cable back

```sh
docker exec salt-demo-router ip link set main0 up
```

### Find the missing setting

```sh
docker exec salt-demo-router ip route show 192.0.2.80/32
```

The preferred route is still missing. Apply the saved rule again to restore it.

### Repair with Salt

```sh
docker exec salt-demo-master salt --no-color router state.apply prefer
```

### Check the repaired path

```sh
docker exec salt-demo-router ip route get 192.0.2.80 from 10.193.11.10 iif office0
```

### Confirm recovery

```sh
docker exec salt-demo-client ping -c 3 -W 1 192.0.2.80
```

Check for three replies after the lookup picks main0. In a real deployment save the old settings, keep another way in, test one router, stop if checks fail and verify saved routes after restart.

## Cleanup

From this folder, run this even if you stopped partway through.

```sh
docker compose -p salt-demo down -v
```

Removing these containers removes their temporary keys, routes and virtual cables. The local rule stays in the states folder. Leave shared images in place.

[Salt source code](https://github.com/saltstack/salt)
