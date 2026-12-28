# AI-assisted network monitoring with Nightingale

Watch a file travel from East to West. Turn off East's network connection. Compare a slow download with a missing report, ask Nightingale to check the evidence, and bring the connection back.

This lab uses [Nightingale](https://github.com/ccfos/nightingale) 9.4.0 and adapts its [small Compose setup](https://github.com/ccfos/nightingale/tree/0ce4b92/docker/compose-playground). It uses real traffic and the built-in agent. There is no sample data generator. The charts start empty.

## Before starting

Use a private, disposable lab. Run the commands one at a time from this folder in Ubuntu with Docker Compose and Python 3. Windows Subsystem for Linux works. The Docker service needs access to the image store. Both Alpine Linux hosts need package downloads. Use a browser on the same computer. Port 23761 must be free. Check Windows listeners with Get-NetTCPConnection, Linux listeners with ss -ltn, and the port list in docker ps. Use this project name only if no existing lab uses it.

Only Nightingale is published, on the local computer. The file service on East is for this test only. Never put private files on it. Only East has permission to change its network connection. The collectors share network views with the test hosts. Processor and memory readings can reflect the same underlying Linux system.

Start with a new database. The setup and rules use the first business group and source number 1, the built-in measurement store. Check both numbers before using a different installation. The packaged sign-in is for evaluation only. Get the initial administrator details from the [upstream quick start](https://github.com/ccfos/nightingale#quick-start). Change the password for any continuing use. Keep the lab private and remove it when done.

In your shell, supply the current Nightingale password and the key for an OpenAI-compatible model service without showing them. Replace the example address with a service the Nightingale container can reach. The model must support tools and the exact model name in setup.py. Use only test data that may be shared with that service.

```bash
read -rs -p 'Nightingale password ' N9E_PASSWORD
export N9E_PASSWORD
read -rs -p 'Model key ' MODEL_KEY
export MODEL_KEY
export OPENAI_API_BASE=https://model.example.org/v1
```

## Start the services

```bash
docker compose -p nightingale-demo config --services
docker compose -p nightingale-demo pull nightingale east-meter journal
docker compose -p nightingale-demo up -d nightingale journal east west
docker compose -p nightingale-demo ps --services --status running
```

Nightingale keeps settings in SQLite, temporary records in Mini Redis and measurements in its built-in time series database. VictoriaLogs keeps the separate download records. Both stores keep one day of readings or logs. The Categraf image uses a moving tag. The tested collector reported version 0.5.30.

## Prepare the two hosts

```bash
docker compose -p nightingale-demo exec -T east apk add iperf3 iproute2 iputils curl
docker compose -p nightingale-demo exec -T west apk add iperf3 iputils curl
docker compose -p nightingale-demo exec -T east truncate -s 1M file
docker compose -p nightingale-demo exec -d east python -m http.server
docker compose -p nightingale-demo exec -d east iperf3 -s
docker compose -p nightingale-demo exec -T west ping -c 3 east
docker compose -p nightingale-demo exec -T west curl -sI http://east:8000/file
```

Check for three replies and a file length of 1048576 bytes. The header check alone does not transfer the file. Start the repeated full download and the collectors next.

```bash
docker compose -p nightingale-demo exec -d west python /probe.py
docker compose -p nightingale-demo up -d east-meter west-meter
docker compose -p nightingale-demo ps --services --status running
```

## Set up Nightingale

Wait until [the local page](http://127.0.0.1:23761) answers. Run each setup action once on the new database. The model settings are saved in Nightingale. Treat its storage as private.

```bash
python3 setup.py model
python3 setup.py logs
python3 setup.py charts
```

1. Sign in privately. Select English and the light theme. Open Hosts and choose All hosts. Check for east and west.
2. Open Dashboards and choose Link check. Pick the last five minutes. Allow at least a minute for readings. West should receive a file about every three seconds. The charts show incoming bytes per second averaged over 30 seconds.
3. Open Alert rules. Choose the default business group. Choose Import, then Import alert rules. Paste all of rules.json and import. Turn on both switches. These rules have no message destination.
4. East stopped reporting checks for a minute without readings. West downloads slowed checks for less than 50000 received bytes per second. Each rule checks every ten seconds and requires ten seconds of trouble. These limits are for this lab only.

## Test the network

The first stream uses Transmission Control Protocol, which checks delivery. The second uses User Datagram Protocol, which sends individual packets without retrying lost ones. Compare their receiver summaries and refresh Link check. Look for the rise on East.

```bash
docker compose -p nightingale-demo exec -T west iperf3 -c east -t 6 -b 12M -i 3
docker compose -p nightingale-demo exec -T west iperf3 -c east -u -t 6 -b 6M -i 3
```

## Cause one fault

Use only the East container. Docker can still run the repair command while this link is down. Ping and the file request should fail. The last command reads two records from the log store.

```bash
docker compose -p nightingale-demo exec -T east ip link set eth0 down
docker compose -p nightingale-demo exec -T east ip -br link show eth0
docker compose -p nightingale-demo exec -T west ping -c 2 -W 1 east
docker compose -p nightingale-demo exec -T west curl -sSI -m 2 http://east:8000/file
docker compose -p nightingale-demo exec -T west curl -s 'journal:9428/select/logsql/query?query=*&limit=2'
```

Refresh Link check and Active events after about 90 seconds. Compare the low West rate with missing East readings. In Nightingale AI, use this request.

> Read only. Never change anything. Use tools to check both current alerts, rate(net_bytes_recv{ident="west",interface="eth0"}[30s]) for the last 5 minutes and the latest Downloads logs for host west sorted newest first. Check for timeouts. Answer in plain English under 75 words. State evidence, a possible cause and one safe check. No addresses, links or commands.

The request guides the model. It does not enforce access rights. Check each statement against the original records. If a tool stops early or the answer misses an event, record that gap. A timeout alone cannot prove which part failed.

## Restore and check

```bash
docker compose -p nightingale-demo exec -T east ip link set eth0 up
docker compose -p nightingale-demo exec -T east ip -br link show eth0
docker compose -p nightingale-demo exec -T west ping -c 2 east
docker compose -p nightingale-demo exec -T west curl -sI http://east:8000/file
```

Check for UP, replies and a successful file header. If the service is back but East is slow to report, restart just its collector.

```bash
docker compose -p nightingale-demo restart east-meter
```

Refresh the dashboard and Active events. Allow time for the rate window and rule checks. Look in Historical events for the earlier warnings. If a chart is empty, check All hosts, the interface name in meter/input.net/net.toml, and the source number. If the rate stays low, check the file and that probe.py is still running. If a log is missing, check the journal service and the request format in probe.py.

## Remove the lab

The next command deletes the containers, network and saved data for this project. Keep any needed records first.

```bash
docker compose -p nightingale-demo down -v
unset MODEL_KEY OPENAI_API_BASE N9E_PASSWORD
```

For a real rollout, start with a small group, change default sign-in details, restrict access, protect connections, review what the model can read and keep people in charge of changes. Choose limits from normal busy and quiet periods. Test both warnings and recoveries with the people who will receive them.
