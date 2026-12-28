# Run a private Headscale lab

Two Tailscale clients called Oak and Pine join Control, a Headscale server. Test the private path first, then send a short web message. No host ports are published. The server is managed by command line.

Use a fresh, trusted Linux lab with Bash, Docker Engine, Compose, jq, sed, the Linux tunnel device and internet access. You need permission to run Docker. Run all steps in the same Bash session from this folder. Keep tracing off. Do not run this alongside an existing project with these names.

## Limits

These versions match a teaching exercise. Use supported releases and secure web connections for real deployments. The address for Control here uses plain HTTP inside Docker. Do not expose it. Both clients can talk to each other. Each can manage its own network and loses its identity on restart. Keep the records volume private. The exercise tests direct traffic, not relay availability.

[Headscale source](https://github.com/juanfont/headscale) · [Tailscale source](https://github.com/tailscale/tailscale)

## Walkthrough

### The lab folder

ls = list files     -1 = one per line

```bash
ls -1
```

### Check Docker

Server.Version = the running Docker service version

```bash
docker version --format '{{.Server.Version}}'
```

### Check Compose

-p = project name     --short = just the version

```bash
docker compose -p headscale-demo version --short
```

### Check the tunnel device

tun = tunnel device for network packets

```bash
ls /dev/net/tun
```

### The plan for Control

YAML Ain’t Markup Language = settings grouped with spaces

```bash
sed -n '1,8p' compose.yaml
```

### The plan for Oak

tailscaled = background program     mem = memory

```bash
sed -n '9,16p' compose.yaml
```

### Pine and shared storage

NET_ADMIN = permission to manage this container’s network

```bash
sed -n '17,30p' compose.yaml
```

### How clients find Control

HTTP = Hypertext Transfer Protocol, the rules for web requests

```bash
sed -n '1,8p' config.yaml
```

### Save names and addresses

DNS = Domain Name System, a way to look up names

```bash
sed -n '9,15p' config.yaml
```

### A place to pass packets along

DERP = Designated Encrypted Relay for Packets

```bash
sed -n '16,25p' config.yaml
```

### Check the plan

--services = names in the plan

```bash
docker compose -p headscale-demo config --services
```

### Download Headscale

pull = download     --quiet = hide progress

```bash
docker compose -p headscale-demo pull --quiet control
```

### Download Tailscale

pull = download     --quiet = hide progress

```bash
docker compose -p headscale-demo pull --quiet oak
```

### Start Control

up = create and start     -d = leave running

```bash
docker compose -p headscale-demo --progress quiet up -d control
```

### Check Headscale

JSON = JavaScript Object Notation, a way to write records

```bash
docker exec headscale-demo-control headscale users list -o json | jq length
```

### Create a lab owner

class = owner of the two devices

```bash
docker exec headscale-demo-control headscale users create class
```

### Find the owner number

id = identifying number     tsv = tab separated values

```bash
docker exec headscale-demo-control headscale users list -o json | jq -r '.[] | [.id,.name] | @tsv'
```

### Start Oak

up = create and start     -d = leave running

```bash
docker compose -p headscale-demo --progress quiet up -d oak
```

### Make a ticket for Oak

ticket = private one use key     5m = five minutes

Use the number for class from the user list. The ticket is good for five minutes and one use. Stop on errors. Do not print or share it.

```bash
ticket=$(docker exec headscale-demo-control headscale preauthkeys create --user 1 --expiration 5m 2>/dev/null)
```

### Join Oak

auth = proof of permission     timeout = wait limit

```bash
docker exec headscale-demo-oak tailscale up --login-server=http://control:8080 --auth-key="$ticket" --accept-dns=false --timeout=20s
```

### Check Oak

ip = Internet Protocol     -4 = version four

```bash
docker exec headscale-demo-oak tailscale ip -4
```

### Start Pine

up = create and start     -d = leave running

```bash
docker compose -p headscale-demo --progress quiet up -d pine
```

### Make a ticket for Pine

ticket = private one use key     5m = five minutes

Use the number for class from the user list. The ticket is good for five minutes and one use. Stop on errors. Do not print or share it.

```bash
ticket=$(docker exec headscale-demo-control headscale preauthkeys create --user 1 --expiration 5m 2>/dev/null)
```

### Join Pine

auth = proof of permission     timeout = wait limit

```bash
docker exec headscale-demo-pine tailscale up --login-server=http://control:8080 --auth-key="$ticket" --accept-dns=false --timeout=20s
```

### Check Pine

ip = Internet Protocol     -4 = version four

```bash
docker exec headscale-demo-pine tailscale ip -4
```

### Read the device list

Name     /     Private address     /     Connected to Control

```bash
docker exec headscale-demo-control headscale nodes list -o json | jq -r '.[] | [.given_name,.ip_addresses[0],.online] | @tsv'
```

### Find the path to Pine

via = path taken     ms = milliseconds, thousandths of a second

Use the address shown for Pine in this and all following tests. A direct ping reply shows an address and port after via.

```bash
docker exec headscale-demo-oak tailscale ping --c 5 100.64.0.2
```

### Check ordinary packets

icmp_seq = echo number     ttl = time to live, a limit on hops

```bash
docker exec headscale-demo-oak ping -c 2 100.64.0.2 | head -n 3
```

### Install curl on Oak

apk = Alpine Package Keeper     curl = web request tool

```bash
docker exec headscale-demo-oak apk add --no-cache --quiet curl
```

### Try a closed door

-sS = show errors     -i = include reply details

Expect this request to fail. Nothing is listening yet.

```bash
docker exec headscale-demo-oak curl -sSi --max-time 10 http://100.64.0.2:8081
```

### Give Pine one reply

sh = shell, a command reader     nc = Netcat, a network tool

```bash
docker exec -d headscale-demo-pine sh -c "printf 'HTTP/1.0 200 OK\r\nContent-Length: 16\r\n\r\nHello from Pine!' | nc -l -s 100.64.0.2 -p 8081"
```

### Read the web reply

200 = request succeeded     Content-Length = bytes to expect

Expect a successful reply and Hello from Pine! Start the one-use listener again before repeating.

```bash
docker exec headscale-demo-oak curl -sSi --max-time 10 http://100.64.0.2:8081
```

### Check the route Oak uses

dev = device     src = source address     uid = user number

```bash
docker exec headscale-demo-oak ip route get 100.64.0.2 | head -n 1
```

## Remove this lab

This erases the devices, records and keys in the lab volume. Run even after an error.

```bash
unset ticket
docker compose -p headscale-demo down -v
```
