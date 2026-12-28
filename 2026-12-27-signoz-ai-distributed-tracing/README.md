# Which call slowed down?

An order goes from Shop to Orders to Stock. Toxiproxy sits between Orders and Stock. It can hold a request on its way to Stock. The same path stays in use for all three tests.

A trace follows one request. A span times one step. The three Python services send these records, counts and log messages to the OpenTelemetry collector. OpenTelemetry gives programs a common way to report their work. The collector passes the data to ClickHouse. SigNoz shows it. ZooKeeper helps coordinate storage. SQLite holds SigNoz settings.

The artificial intelligence assistant uses Model Context Protocol (MCP), a common way to call tools. It can read two traces through [SigNoz MCP](https://github.com/SigNoz/signoz-mcp-server). It cannot change the delay. The client sends the selected step names and times to your model. Use test data only.

## Prepare a private work area

Use Bash on Linux or Ubuntu under Windows Subsystem for Linux. Have Git, Python 3.10 or later, Docker with Compose v2 or newer, and an approved model service ready. You need internet access for the downloads. Use a fresh folder outside any repository. Never commit that folder. It will hold your temporary login, key and generated settings.

Run each command separately. Start in the folder with this guide.

```bash
lab="$PWD"
umask 077
mkdir "$HOME/order-work"
cd "$HOME/order-work"
git clone --depth 1 --branch v0.129.0 https://github.com/SigNoz/signoz signoz-upstream
python3 "$lab/prepare.py"
export SIGNOZ_TOKENIZER_JWT_SECRET="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
```

The [SigNoz source](https://github.com/SigNoz/signoz/tree/v0.129.0/deploy/docker) is pinned because this version includes a Compose file. The helper checks the revision, changes paths, limits access to this computer and adds services from services.yaml. The generated stack.yaml uses signoz-demo-net. Keep the same shell open. The exported random value protects login sessions.

Check for existing resources before starting. Pick a clean machine if the project name or ports are in use. On Windows also check listening ports with Get-NetTCPConnection in PowerShell.

```bash
ss -ltn
docker ps -a
docker network ls
docker volume ls
docker compose -p signoz-demo -f stack.yaml config --services
```

Only three ports are published, all on 127.0.0.1. Port 13080 opens SigNoz, 13081 controls Toxiproxy and 13082 handles MCP. Other programs on this computer can reach them. Use a private test machine. Inside Docker, the collector takes data on 4318. Shop, Orders and Stock each listen on 8000 in separate containers. Orders reaches Stock through delay on 9000.

## Start the lab

Run the cleanup command at the end even if a step fails. Download the images and start storage, the setup jobs, SigNoz and the collector.

```bash
docker compose -p signoz-demo -f stack.yaml pull
docker compose -p signoz-demo -f stack.yaml up -d signoz otel-collector signoz-telemetrystore-migrator
docker compose -p signoz-demo -f stack.yaml ps -a
docker compose -p signoz-demo -f stack.yaml logs --tail 6 otel-collector
```

Wait for the collector to report that it is running. The migration job prepares tables and can take several minutes. An exit code of zero for a setup job means success. Check the logs again if it is still waiting.

```bash
python3 "$lab/control.py" setup
docker compose -p signoz-demo -f stack.yaml up -d shop orders stock delay reader
python3 "$lab/control.py" route
docker compose -p signoz-demo -f stack.yaml logs --tail 5 shop orders stock
```

Setup creates a random password and a key with the viewer role. Keep private.json private. Use its email and password to sign in at http://127.0.0.1:13080 outside any screen share. Pick the light theme. The three services install the Python OpenTelemetry sender at startup. Wait for installation to finish. The route command tells Toxiproxy to pass calls to Stock.

## Compare real requests

```bash
docker compose -p signoz-demo -f stack.yaml exec -T shop python - < "$lab/send.py"
```

Each line gives the web reply code, trace number and total time in milliseconds. A 200 means the request succeeded. Save the last trace number. Open Traces in SigNoz. To go straight to the five steps, append the trace number to http://127.0.0.1:13080/trace/ in the signed-in browser.

```bash
python3 "$lab/control.py" slow
docker compose -p signoz-demo -f stack.yaml exec -T shop python - < "$lab/send.py"
```

This adds 450 milliseconds toward Stock. Save one new trace number. Allow time for the collector to send the spans. Set the model service address to your own compatible base address, including /v1. The example address is a placeholder. The client expects qwen4-uncensored:latest and a service that accepts tool calls.

```bash
export OLLAMA_BASE_URL=https://model.example.org/v1
read -r -p "Before trace number? " before
read -r -p "Delayed trace number? " during
python3 "$lab/ask.py" "$before" "$during"
```

The client allows one comparison. reader.py uses signoz_search_traces with one exact trace number at a time, within the last hour. It requires five steps per request. Compare the model answer with the same two traces in SigNoz. Look at call stock under Orders and receive stock under Stock. A long call with short work at Stock narrows down the wait. It does not prove a particular cable, device or cause. Do not add times for steps that contain one another.

```bash
python3 "$lab/control.py" clear
docker compose -p signoz-demo -f stack.yaml exec -T shop python - < "$lab/send.py"
```

Check the new times. Open a fresh trace. The old trace keeps its original times. Look for Received order in Logs and orders.received in Metrics.

## If something looks wrong

- A refused connection can mean the Python packages are still installing. Check each service log.
- A 502 means the next call failed. Check the route and the Stock service.
- For missing spans, check collector logs, the time range and the trace number. Wait for all five steps. A broken link between steps can split one order across several traces.
- Some newer MCP detail tools get a web page from an older SigNoz release. The client uses trace search instead.
- If the delay is missing, confirm Orders uses delay:9000 and choose a request sent after the rule was added.
- Before using this approach with real customers, restrict access, remove personal data, set storage limits, test how many requests to record and agree on a way to undo changes. Keep delay tests in a separate lab.

## Remove the lab

This deletes this project's containers, network and stored data. Run from the private work folder.

```bash
docker compose -p signoz-demo -f stack.yaml down -v
unset SIGNOZ_TOKENIZER_JWT_SECRET
rm -f private.json
```

Discard the private work folder after checking that you no longer need it. The downloaded images may still be in your Docker cache.
