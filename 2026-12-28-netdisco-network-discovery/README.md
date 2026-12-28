# Discover a link with Netdisco

Start with just Oak. Can Netdisco find Pine and identify both ends of the cable?

These are two Linux software switches. Each has a bridge that passes traffic, a management connection named eth0, a direct port named swp1 and an unused software port named swp2. The direct cable is a pair of connected Linux network interfaces. No device records are loaded into the database.

| Purpose | Oak | Pine |
| --- | --- | --- |
| Management | 10.136.0.11 | 10.136.0.12 |
| Direct bridge link | 192.0.2.1 | 192.0.2.2 |

Use a disposable Linux lab with Docker Engine, Compose, OpenSSL, iproute2, nsenter and root access. The demo used Ubuntu 24.04 inside Windows Subsystem for Linux. Work in this folder in a Linux shell as root. Use Linux line endings. Check that the address ranges and local port 13500 are free. Allow internet access for package and image downloads. A local Docker Engine must share the Linux host where link.sh runs.

## Prepare the switches

Make new private values once. Never publish the generated .env file. Keep this folder private while running the lab. On Windows drives the Windows folder permissions apply.

```sh
sh keys.sh
```

Build the shared switch package.

```sh
docker compose -p netdisco-demo build oak
```

Start both switches.

```sh
docker compose -p netdisco-demo up -d oak pine
```

Join the two running switches. Run once per fresh pair.

```sh
sh link.sh
```

Check the ports, then send three messages across the direct link.

```sh
docker exec netdisco-demo-oak ip -br link
```

```sh
docker exec netdisco-demo-oak ping -c 3 192.0.2.2
```

Link Layer Discovery Protocol (LLDP) carries local announcements. Give it up to a minute, then look for Pine and swp1.

```sh
docker exec netdisco-demo-oak sh /neighbor.sh
```

Simple Network Management Protocol (SNMP) lets us request a fact. Ask Pine for its system name.

```sh
docker exec netdisco-demo-oak sh /ask.sh
```

## Start Netdisco

Start storage, prepare the tables, then start the reader and the website.

```sh
docker compose -p netdisco-demo up -d db
```

```sh
docker compose -p netdisco-demo up -d setup
```

```sh
docker compose -p netdisco-demo up -d worker web
```

Create the local administrator in a private terminal. This prints a fresh password. Running it again resets that password.

```sh
docker exec netdisco-demo-worker netdisco-do password -e admin -p admin
```

Open http://127.0.0.1:13500/ and sign in as admin. Enter only 10.136.0.11 in Discover. Wait for the worker. Open Inventory and choose linux. Check both system names. Open Oak, then Ports. Select Port, Description, Connected Devices and Up/Down Status and choose Update View. Compare the swp1 row with Pine and the Neighbors map.

## Two tests

Send a request with a different community value. Expect a timeout. Repeat the original ask command to check recovery.

```sh
docker exec netdisco-demo-oak sh /ask.sh wrong
```

Turn off only the spare port.

```sh
docker exec netdisco-demo-oak ip link set swp2 down
```

Read the state locally.

```sh
docker exec netdisco-demo-oak ip -br link show swp2
```

Ask the worker to read Oak again. Reload Ports and compare swp2 with swp1.

```sh
docker exec netdisco-demo-worker netdisco-do discover -d 10.136.0.11
```

If Pine is missing, check announcements first. Confirm the advertised address is reachable from the worker and that the read settings match. If the site is empty, check the worker and database. The homepage counts can lag behind inventory.

This isolated exercise uses SNMP version 2c, which sends the read value without encryption. Keep the local AgentX connection inside these single-purpose containers. Keep other devices off the lab network. For real deployments limit discovery to approved addresses, use authenticated and encrypted SNMP version 3 where supported and protect browser access.

## Remove this lab

This deletes the lab database and settings. Save any records you need first.

```sh
docker compose -p netdisco-demo down -v
```

Remove the generated .env file from this folder after teardown.

Upstream software is maintained at [Netdisco](https://github.com/netdisco/netdisco) and [Netdisco Docker](https://github.com/netdisco/netdisco-docker). The tested release was 2.123001. The upstream latest image tags can change.
