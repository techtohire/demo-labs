# Change one router setting with NETCONF and RESTCONF

Edge is a temporary Linux router. It can forward Internet Protocol version 4 traffic. The exercise changes its location label in Clixon, the service that manages settings. It leaves routes, links and login access alone. A route lookup shows where Linux would send a packet. The lab does not send user traffic through two networks.

The Network Configuration Protocol (NETCONF) uses named actions over Secure Shell. RESTCONF uses web requests to read and change a setting. REST stands for Representational State Transfer. Both use the same model in [edge.yang](edge.yang). YANG means Yet Another Next Generation. Think of the model as a list of fields and rules. The only field here is system → location. It takes 1 to 24 characters.

## What you need

Use Windows Command Prompt in this folder. The commands below assume Ubuntu-24.04 in Windows Subsystem for Linux with Docker and its Compose tool working there. Save the shell scripts with Linux line endings. Downloading the repository as a ZIP file and extracting it preserves them. The first run needs internet access for Alpine Linux packages and GitHub downloads.

On Linux, drop `wsl -d Ubuntu-24.04 --` and replace the word `edge` at the start of commands with `docker exec netconf-demo-router`. Use `cat` in place of Windows `type`.

## What runs where

- Compose starts one container on netconf-demo-net. Docker uses the Alpine 3.22 image. The folder you opened appears at /lab as a read-only view.
- The client and server run together inside Edge. Neither port is published to your computer. The address 127.0.0.1 leads back to Edge.
- OpenSSH listens on port 830 and starts clixon_netconf. The client checks the server key and uses a temporary key limited to the NETCONF program.
- curl contacts clixon_restconf on port 443. Both sides show a certificate signed by a temporary local issuer. There is no web dashboard.
- [settings.xml](settings.xml) points both services at the same settings process through /run/edge.sock. The storage folder is /run/store. This lab starts empty. Removing the container discards the setup.
- Use only in a disposable lab. Both clients run with administrative access inside the container. The keys, issuer and server live together for this exercise. Use separate identities and limited permissions on real devices.

## Start in a fresh folder

Run one line at a time. Stop if a command fails. If a matching container, project or network already exists, check who owns it before continuing. Use the cleanup command at the bottom after a failed setup you started.

```bat
dir /b compose.yaml
wsl -d Ubuntu-24.04 -- docker --version
wsl -d Ubuntu-24.04 -- docker compose version
wsl -d Ubuntu-24.04 -- docker ps -a --filter name=netconf-demo
type compose.yaml
wsl -d Ubuntu-24.04 -- docker compose -p netconf-demo up -d
type edge.cmd
edge hostname
edge cat /proc/sys/net/ipv4/ip_forward
```

Look for Edge and a forwarding value of 1. The edge.cmd helper runs the rest of your line inside the router.

## Install once per fresh container

```bat
edge sh packages.sh
edge sh lookup
edge sh build.sh
```

The package script installs build tools, network tools and secure clients. The lookup asks Linux how it would reach a documentation address. The build script fetches fixed revisions of [CLIgen](https://github.com/clicon/cligen) and [Clixon](https://github.com/clicon/clixon). It builds the helper first, then Clixon with its built-in web service. The last message should name /usr/local. Look in /tmp/packages.log, /tmp/cligen.log or /tmp/clixon.log inside Edge if a step fails.

```bat
type edge.yang
type settings.xml
type ssh.conf
edge sh identity.sh
edge sh start.sh
edge sh ports
```

Check for both listening ports. The identity script makes new keys and certificates valid for one day. File names are safe to inspect. Keep key contents private. Check /run/web.log and /run/ssh.log inside Edge if a listener is missing.

## Establish a return point

```bat
type web
type home.json
edge sh web home.json
```

One file selects PUT, which writes the value. Look for 201 on creation. Without a file, the same script sends GET, which reads the value. Check the status number each time. The script shows error replies too.

## Read, edit, check and commit

```bat
type hello.xml
edge sh greet
type read.xml
edge sh talk read
type south.xml
edge sh talk south
type pending.xml
edge sh talk pending
edge sh talk read
```

Look for the candidate feature in the server greeting. The draft should now say South rack while running still says Bench. Stop if they differ from that plan. Only one writer should use this lab. A commit applies the whole draft.

```bat
type apply.xml
edge sh talk apply
edge sh talk read
```

Check for South rack in running. The talk script displays just the action reply. For the full exchange run `edge sh nc read close`. The file named nc is this lab's shell client. It sends a greeting, then the named files in order over Secure Shell. It uses the NETCONF 1.0 end marker and adds line breaks between tags for reading. This small single-user client uses fixed requests. It does not implement general feature negotiation, locking or a production error handler.

## Read through the web service and replace the label

```bat
edge sh web
type north.json
edge sh web north.json
edge sh web
edge sh talk read
```

The first read should return South rack. A 204 reply means success without a body. Both final reads should say North rack.

## Try a bad value and restore the good one

```bat
type long.json
edge sh web long.json
edge sh web
```

Look for 400 and a length error. Confirm North rack is still active before restoring Bench.

```bat
edge sh web home.json
edge sh talk read
type guide.txt
```

If a request times out, check the current setting before writing again. Review [the rollout checklist](guide.txt) before planning work on real devices.

## Remove only this lab

From the same folder, run this even if installation failed.

```bat
wsl -d Ubuntu-24.04 -- docker compose -p netconf-demo down -v
```

This removes Edge and its network. Your lesson folder stays on disk.
