# Dark web and SSH services with OpenZiti

Build a disposable overlay with [OpenZiti](https://github.com/openziti/ziti) v2.0.9 and the [Linux tunneler](https://github.com/openziti/ziti-tunnel-sdk-c) v1.22.1. Both applications listen inside a private Docker bridge. Neither application has a published port. The client has no interface on that bridge.

## Topology

```text
                    ctrl 10.203.1.10:1280
                 enrollment and authorization
                              |
client tunneler  ---->  edge router  <----  hosting tunneler
10.203.1.40           10.203.1.20:3022      10.203.1.30
edge 10.203.1.0/24                              |
                                     private 10.203.2.30
                                                |
                                +---------------+--------------+
                          web 10.203.2.80:80          ssh 10.203.2.22:22
```

The arrows show who initiates connections. The host opens a local TCP connection for each authorized session. The internal bridges have no external default route. The client uses a TUN device, local DNS at 10.204.0.2 and synthetic addresses in 10.204.0.0/16. These addresses can change after a policy update.

| Service | Client intercept | Host destination |
| --- | --- | --- |
| web | portal.ziti:80 | 10.203.2.80:80 |
| ssh | shell.ziti:22 | 10.203.2.22:22 |

## Prerequisites

Use a disposable Linux x86-64 Docker environment or WSL Ubuntu 24.04 with Bash, jq, Docker Engine, the Compose plugin, /dev/net/tun and permission to grant NET_ADMIN to the client container. Use the standard Compose naming scheme. Check that the three ranges above are free. Reserve the project name and label `openziti-ztna-demo` for this lab. Building requires Docker Hub, Debian package mirrors and GitHub release access.

Run from this folder in Bash. Build the shared image and fetch nginx before starting.

```bash
source tools.sh
dc config -q
dc build ctrl
dc pull web
```

Choose either the automated or manual setup on a clean project. Both create the same objects. Run the tests below, then clean up. The quickstart controller, single router and isolated admin login are for a local exercise. Anyone with Docker access can retrieve lab credentials. Keep the containers, volume and logs private.

## Automated setup

```bash
bash start.sh
```

Expect HTTP 200, the SSH user `mike`, hostname `private-ssh`, an online router, Dial Y and empty published port maps. Continue with the tests. If startup fails, check the build, network ranges and TUN device before retrying.

## Manual setup

### 1. Start the controller and router

```bash
dc up -d ctrl
ready
login
ziti version
dc up -d router
router_up
ziti edge list edge-routers
```

Wait for ONLINE to become true. The login helper reads the generated password in the controller. The router_up function creates the router, transfers its one-time token and grants identities and #apps services access to that router. Inspect the commands with `type router_up`. Sharing a router alone grants no application access.

### 2. Isolate the applications and start the endpoints

```bash
dc up -d web ssh host client
ssh_setup
ports
networks
```

The endpoint processes wait for enrollment. The SSH helper installs the client's public key on the server and pins the SSH host key on the client. Application authentication remains separate from overlay authorization. An image may report 80/tcp even when its published map is empty.

### 3. Create and enroll identities

```bash
ziti edge create identity host -a hosts -o host.jwt
token host
run host ziti edge enroll host.jwt -o host.json --rm
ziti edge create identity client -a clients -o client.jwt
token client
client ziti edge enroll client.jwt -o client.json --rm
identities
```

The ziti helper runs the CLI inside ctrl. Each token moves to the intended container through a pipe. Enrollment consumes it and --rm removes its file. Expect a cert authenticator and no pending enrollment for both endpoints. Never export the identity files. If enrollment fails, verify the controller clock and issue a fresh token or rebuild this disposable lab.

### 4. Define the services and policies

```bash
cat web.in web.out ssh.in ssh.out
ziti edge create config web-in intercept.v1 "$(cat web.in)"
ziti edge create config web-out host.v1 "$(cat web.out)"
ziti edge create service web -c web-in,web-out -a apps
service_pair ssh
publish
grant
policies
advise client
advise host
bindings
```

The service_pair helper repeats the same three commands for SSH. Bind matches #hosts to #apps. Dial matches #clients to #apps. Use `type publish grant` to read the CLI syntax. Allow several seconds for both terminators to appear. The advisor checks permissions and common routers. Use the policy list to identify the matching grant.

## Compare direct and overlay connections

```bash
ports
networks
direct_web
direct_ssh
client ip route
visible
events
web
shell
dc logs --tail 1 web
```

Run interactively because both direct commands should return nonzero. Expect a failed connection and an unreachable network. The authorized client sees web and ssh. The web request returns the private page, and SSH prints mike and private-ssh. The nginx access log shows 10.203.2.30 as the peer.

## Revoke and restore

```bash
revoke
advise client
bindings
visible
web
shell
run host curl -fsS http://10.203.2.80
grant
advise client
web
shell
```

Pause a few seconds after each policy change for the tunnelers to refresh. Check fresh requests. Expect Dial N, an empty service list and failed name resolution after revocation. The host can still reach the web server. After restoration, expect Dial Y and both requests to succeed again.

## Diagnose failures

- Check `ziti edge list edge-routers`, `identities`, `bindings` and `host_log` in that order. An authorized dial still needs an online router and a bound service.
- Compare `client curl --max-time 4 http://portall.ziti` with `web`. The extra letter misses the intercept. Inspect `cat web.in` and `events`.
- To see overlapping grants, start with access restored and run the following. The extra grant still allows web while SSH loses permission.

```bash
ziti edge create service-policy extra Dial --identity-roles @client --service-roles @web
policies
revoke
advise client
advise client ssh
grant
ziti edge delete service-policy extra
```

## Cleanup

```bash
source tools.sh
cleanup
docker ps -a --filter label=lab=openziti-ztna-demo
docker network ls --filter label=lab=openziti-ztna-demo
docker volume ls --filter label=lab=openziti-ztna-demo
```

The helper runs `docker compose -p openziti-ztna-demo down -v --remove-orphans` and clears any remaining resources bearing the lab label. Expect three empty inventories. The build image stays cached. Recreate the project from scratch for another session.
