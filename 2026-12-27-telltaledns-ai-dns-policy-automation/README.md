# Staff and guest name lookups with TelltaleDNS

This is a disposable lesson for Windows with Ubuntu 24.04 in Windows Subsystem for Linux (WSL). It uses [TelltaleDNS](https://github.com/paimonsoror/telltaledns) 0.14.0. Docker Engine and Docker Compose must work in Ubuntu. Use Python 3.12 on Windows. No Python packages are needed.

The Domain Name System (DNS) looks up names. The Model Context Protocol (MCP) lets a program discover and call tools. Here the program reads the server's tool descriptions and asks a separate model for the values to send. This is a guided exercise. Each English request in policy.py has an allowed tool and a separate exact check. The model supplies the values. A mismatch stops that call. To change the exercise, update the request, checks and permitted choices together.

## Before you start

Use a fresh lab. Check that the project name, network and volume names are unused. Check that 10.203.67.0/24 is free on your system and Docker networks. Check Windows and Linux listeners and Docker port listings. Ports 13553 and 13580 must be free. Keep these ports local. Each client installs bind-tools from the Alpine package service when it starts.

Use a trusted, separate Ollama service with qwen4-uncensored:latest available. Set OLLAMA_BASE_URL in the Windows PowerShell window you will use. Replace this example with the address of your service. The client uses /api/chat. It sends the request and field descriptions. Keep sensitive names out of requests.

```powershell
$env:OLLAMA_BASE_URL = 'https://model.example.org'
```

## Start in the folder containing compose.yaml

Run each command separately. From PowerShell, open Ubuntu in this folder.

```powershell
wsl.exe -d Ubuntu-24.04
```

In Ubuntu run these one at a time.

```sh
docker compose -p telltaledns-demo pull dns
docker compose -p telltaledns-demo up -d
docker compose -p telltaledns-demo ps
docker exec telltaledns-demo-staff dig -v
docker exec telltaledns-demo-guest dig -v
```

The service reads telltale.toml. It asks Docker for public answers. The management page is http://127.0.0.1:13580/ and the local DNS port is 13553. Both test clients use port 53 directly inside Docker to keep their source addresses. The two halves of one Docker network represent address ranges from separate virtual local area networks (VLANs). This lab has no switch tags or traffic isolation between those halves.

## Run the client

In Windows PowerShell in this folder run the following once on an empty data volume.

```powershell
python policy.py
```

The program reads the one-time setup code privately. It creates a temporary administrator with a random password and a limited agent key. The operator session and agent key stay in memory. The operator approves. Only the agent applies. This teaching client holds both roles in one process. In a real network give a different person the operator account. For a browser walk-through use that person's separate signed-in session. This script does not print or save a password for later login.

Type plan to ask for a preview. Check every value and the server summary. Type approve and then apply for each intended change. **Reject the fifth plan**, which would block example.net for staff. Plans expire after ten minutes and can become stale after another change. Start over with a fresh volume if you close this one-use client.

In the other window, run the relevant pair one command at a time before and after each change.

```sh
docker exec telltaledns-demo-staff dig @10.203.67.2 example.org A +short
docker exec telltaledns-demo-guest dig @10.203.67.2 example.org A +short
docker exec telltaledns-demo-staff dig @10.203.67.2 desk.home.arpa A +short
docker exec telltaledns-demo-guest dig @10.203.67.2 desk.home.arpa A +short
docker exec telltaledns-demo-staff dig @10.203.67.2 example.net A +short
docker exec telltaledns-demo-guest dig @10.203.67.2 example.net A +short
```

| Step | Check |
| --- | --- |
| 1 and 2 | Staff and guest cover different halves of the address range. |
| 3 | Only guest gets 0.0.0.0 for example.org. The rule also covers names below it. |
| 4 | Both get the staff address for desk.home.arpa. This local record is shared. |
| 5 | After rejection, example.net still works for staff. |
| 6 | Saving quiet alone leaves both clients unchanged. |
| 7 | Wait at least 16 seconds after attaching quiet to guest. Check example.net again. The window runs daily from midnight until 23:59 in Coordinated Universal Time. Test inside the window. |

The final audit lists changes made by the agent, newest first. For a timeout check the containers and target address. For a wrong answer check the source range, schedule, clock and group. Remove +short to see the full reply.

## Interactive commands used in the video

For the same individual steps use `python` instead of starting policy.py. Import the helpers with `from lesson import run, lines, ask, policy` and `import os`. The run helper sends one simple command to Ubuntu. The lines helper shows a range of file lines. Use `policy.setup()` once, then `policy.connect()`. Use `plan = ask(1)` to request the first preview. Use `policy.decide(plan, 'approve')` and then `policy.apply(plan)`. Repeat with the next number. On number five use `policy.decide(plan, 'reject')` and skip apply. End with `policy.audit()`.

## Remove the lab

In Ubuntu, in this folder, run the following. It deletes the temporary accounts, history and changes.

```sh
docker compose -p telltaledns-demo down -v
```

Keep any images that were already present or are in use elsewhere.
