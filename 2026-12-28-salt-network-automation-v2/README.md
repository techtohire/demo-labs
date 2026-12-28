# Pushing and checking network device configs with Salt

Run this disposable routing exercise on a Linux Docker Engine in the same PID namespace as the operator shell. Tested on Ubuntu in WSL with Compose v5.7 and Alpine 3.22. Use a dedicated lab host, root Bash, Compose with interface_name support, iproute2, nsenter, and outbound access to Alpine repositories. Docker Desktop with a remote engine and rootless Docker are unsuitable for the link script. Keep links.sh in LF format.

[Upstream Salt source](https://github.com/saltstack/salt)

## Layout

| Node | Role | Attachment |
| --- | --- | --- |
| master | Salt master, file root /srv/salt | salt-v2-demo-net |
| edge | Salt minion, IPv4 forwarding | mgmt0, lan0 10.203.71.2/24, lan1 10.203.72.2/24 |
| probe | West source | eth0 10.203.71.3/24 |
| target | East destination | eth0 10.203.72.3/24, lo 192.0.2.9/32 |

Only Master and Edge join the management bridge. The script places both ends of each veth pair inside the named lab namespaces. No host ports are published. Port 4505 carries publications and 4506 carries requests and returns. Edge has NET_ADMIN. The master and minion read lab.conf under /etc/salt/master.d and /etc/salt/minion.d respectively. Treat control of the master and write access to states as privileged.

## Replay

Start in this directory. Reserve the project and container names for this lab. Check for overlapping management networks. If Alpine is absent, pull alpine:3.22 first. Run one command at a time. Run links.sh only once per fresh deployment. On any error, use the cleanup command at the end before rebuilding. The links, generated keys, packages and route changes disappear with the containers.

### Preflight and isolated topology

```bash
ls -1
```

```bash
docker compose -p salt-v2-demo version
```

```bash
docker image inspect alpine:3.22 --format '{{.Id}}'
```

```bash
docker compose -p salt-v2-demo config --services
```

```bash
docker compose -p salt-v2-demo up -d
```

```bash
bash links.sh
```

```bash
docker exec salt-v2-demo-edge ip route
```

```bash
docker exec salt-v2-demo-probe ip route
```

```bash
docker exec salt-v2-demo-target ip route
```

Expect both probes to fail. The covering discard prevents management fallback.

```bash
docker exec salt-v2-demo-probe ping -c 2 -W 1 192.0.2.9
```

### Install Salt and start the daemons

```bash
docker exec salt-v2-demo-master apk add --no-cache salt-master
```

```bash
docker exec salt-v2-demo-edge apk add --no-cache salt-minion iproute2
```

```bash
docker exec salt-v2-demo-master cat /etc/salt/master.d/lab.conf
```

```bash
docker exec salt-v2-demo-edge cat /etc/salt/minion.d/lab.conf
```

Wait for both listeners before launching the minion.

```bash
docker exec salt-v2-demo-master salt-master -d
```

```bash
docker exec salt-v2-demo-master netstat -lnt | grep -E "4505|4506"
```

```bash
docker exec salt-v2-demo-edge salt-minion -d
```

### Enroll Edge and verify the control path

Allow a few seconds for registration. Edge should be unaccepted.

```bash
docker exec salt-v2-demo-master salt-key -L
```

```bash
docker exec salt-v2-demo-master salt-key -f edge
```

```bash
docker exec salt-v2-demo-edge salt-call --local key.finger 2>&1 | tail -2
```

Stop unless the complete fingerprints from the two consoles match. Accept only edge and allow time to reconnect.

```bash
docker exec salt-v2-demo-master salt-key -a edge -y
```

```bash
docker exec salt-v2-demo-master salt edge test.ping
```

```bash
docker exec salt-v2-demo-master salt edge test.version
```

### Review the route state and dry run

```bash
docker exec salt-v2-demo-master cat /srv/salt/service.sls
```

```bash
docker exec salt-v2-demo-edge ip route show exact 192.0.2.9/32 via 10.203.72.3 dev lan1
```

Expect a proposed change and Result None. The next lookup should be empty.

```bash
docker exec salt-v2-demo-master salt edge state.apply service test=True
```

```bash
docker exec salt-v2-demo-master salt edge cmd.run 'ip route show exact 192.0.2.9/32'
```

### Apply the state and check transit

Look for return code zero and one change. Confirm the next hop, lookup and two replies.

```bash
docker exec salt-v2-demo-master salt edge state.apply service
```

```bash
docker exec salt-v2-demo-master salt edge cmd.run 'ip route show exact 192.0.2.9/32'
```

```bash
docker exec salt-v2-demo-edge ip route get 192.0.2.9 from 10.203.71.3 iif lan0
```

```bash
docker exec salt-v2-demo-probe ping -c 2 -W 1 192.0.2.9
```

A repeated apply should skip the command and report no changes.

```bash
docker exec salt-v2-demo-master salt edge state.apply service
```

### Diagnose drift with a healthy minion

Lab fault only. This replaces the host route with a discard. Expect loss while test.ping still returns True.

```bash
docker exec salt-v2-demo-master salt edge cmd.run 'ip route replace blackhole 192.0.2.9/32'
```

```bash
docker exec salt-v2-demo-probe ping -c 2 -W 1 192.0.2.9
```

```bash
docker exec salt-v2-demo-master salt edge test.ping
```

```bash
docker exec salt-v2-demo-master salt edge cmd.run 'ip route show exact 192.0.2.9/32'
```

```bash
docker exec salt-v2-demo-master salt edge state.apply service test=True
```

### Repair and verify convergence

The same state repairs the host route. Check the route, traffic and repeat apply.

```bash
docker exec salt-v2-demo-master salt edge state.apply service
```

```bash
docker exec salt-v2-demo-edge ip route show exact 192.0.2.9/32
```

```bash
docker exec salt-v2-demo-probe ping -c 2 -W 1 192.0.2.9
```

```bash
docker exec salt-v2-demo-master salt edge state.apply service
```

### Production rollout checklist

Review the canary selection. Production deployment also requires persistent routing configuration, independent recovery access and a tested rollback.

```bash
docker exec salt-v2-demo-master salt --preview-target edge test.ping
```

```bash
docker exec salt-v2-demo-master cat /srv/salt/service.sls
```

```bash
docker exec salt-v2-demo-edge ip route show table main
```

## Cleanup

```bash
docker compose -p salt-v2-demo down -v
```

The state manages one live route in the main table. It checks destination, next hop and interface. Query errors can look like missing entries in a shell pipeline. Use structured validation and fail closed for production. No scheduler or boot persistence is configured.
