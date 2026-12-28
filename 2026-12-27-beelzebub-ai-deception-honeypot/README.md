# Catching intruders with Beelzebub

Run a defensive exercise with two Beelzebub listeners and a disposable client. All visits in the lesson are authorized tests. Use only this lab's endpoints. Keep the published addresses on loopback.

## Design

The client reaches `decoy:2222` and `decoy:8080` on the internal bridge `beelzebub-demo-net`. The browser reaches the HTTP listener through a TCP forwarder on host loopback. The host SSH port uses the same forwarder. The decoy sees that hop as the source of forwarded connections.

The [upstream Beelzebub project](https://github.com/beelzebub-labs/beelzebub) supplies the application. The lab supplies configuration and helper programs. Matching commands and GET /status use the LLMHoneypot plugin. The relay passes messages to a configured Ollama chat endpoint and checks the returned model name and content. The HTTP status and headers come from the service rule. Qwen generates the report body. The fallback is a fixed 404.

The decoy and client have no attachment to the outbound bridge. The relay and forwarder have both networks. Only the relay receives OLLAMA_BASE_URL. The forwarder connects to two fixed destinations, but both boundary containers have network egress. Use a dedicated lab host. This configuration does not implement a production firewall or a general purpose proxy.

Cloud reporting is disabled. Model requests still leave the internal bridge. Use a trusted, isolated inference service and send only fictional inputs. Raw events can contain submitted credentials, headers and bodies. The display filter leaves the underlying logs intact. Never enter real credentials or execute generated text.

## Prepare

Use Ubuntu with Docker Engine, Docker Compose supporting inline Dockerfiles, Git, curl and jq. Run each command separately from this dated folder. On Windows, use a WSL checkout with Linux line endings. Check that the two loopback ports and the project name are unused. The builder needs access to Go modules and Alpine packages.

```bash
ss -ltn
```

```bash
docker ps --format '{{.Names}} {{.Ports}}'
```

On Windows also check listeners in PowerShell.

```powershell
Get-NetTCPConnection -State Listen | Where-Object LocalPort -in 13022,13080
```

Choose an unused source directory outside the lab repository. Keep these exports in the same shell.

```bash
export UPSTREAM="$HOME/beelzebub-demo-source"
```

```bash
git clone https://github.com/beelzebub-labs/beelzebub "$UPSTREAM"
```

```bash
git -C "$UPSTREAM" checkout d56c909bc39c0a5880e3896b017601786c5b5561
```

Replace the example origin with a trusted Ollama endpoint reachable from the relay. The model tag must be available there. The relay adds the chat path.

```bash
export OLLAMA_BASE_URL='http://ollama.example.test:11434'
```

Warm up once and check the returned model and response before starting. A cached model list alone cannot verify inference.

```bash
curl -fsS --max-time 900 "$OLLAMA_BASE_URL/api/chat" -H 'Content-Type: application/json' -d '{"model":"qwen4-uncensored:latest","stream":false,"think":false,"messages":[{"role":"user","content":"Say ready."}]}'
```

## Run and inspect

```bash
docker compose -p beelzebub-demo up -d --build
```

```bash
docker compose -p beelzebub-demo ps
```

Check for two ready listeners before any visits. Avoid displaying unfiltered logs after testing starts.

```bash
docker compose -p beelzebub-demo logs --tail 3 decoy
```

The visit helper creates a random disposable input for each connection. The lab password rule accepts a shape of input and provides no meaningful access control.

```bash
docker compose -p beelzebub-demo exec -T client visit hostname
```

```bash
docker compose -p beelzebub-demo exec -T client visit ls /srv/archive
```

```bash
bash events.sh SSH
```

Compare the claimed hostname to Docker's metadata. The listing is fictional.

```bash
docker inspect -f '{{.Config.Hostname}}' beelzebub-demo-decoy
```

```bash
docker compose -p beelzebub-demo exec -T client curl -si http://decoy:8080/status
```

Open [the status page](http://127.0.0.1:13080/status) in a local browser. Compare both reports. The values may change on each request.

```bash
bash events.sh HTTP
```

```bash
docker compose -p beelzebub-demo logs --tail 5 relay
```

## Check isolation and diagnose failures

```bash
docker network inspect -f '{{.Internal}}' beelzebub-demo-net
```

```bash
docker inspect -f '{{json .NetworkSettings.Networks}}' beelzebub-demo-decoy
```

```bash
docker port beelzebub-demo-forward
```

```bash
docker compose -p beelzebub-demo exec -T client ip route
```

Expect only a connected route. This local route lookup should report network unreachable without sending traffic.

```bash
docker compose -p beelzebub-demo exec -T client ip route get 203.0.113.8
```

Try an unmatched path. Expect a request event and no new relay completion.

```bash
docker compose -p beelzebub-demo exec -T client curl -si http://decoy:8080/missing
```

If the browser alone fails, check loopback publishing and the forwarder. If inference fails, inspect relay logs, model availability and the service rate limits. A success status alone cannot establish that an answer was generated.

A replacement decoy can have a new SSH host key. Investigate unexpected changes. Only after confirming an intentional replacement in this disposable exercise, recreate the lab client to discard its temporary trust store.

```bash
docker compose -p beelzebub-demo up -d --force-recreate client
```

## Teardown

```bash
docker compose -p beelzebub-demo down -v
```

Remove the two locally built tags only if created for this exercise and unused elsewhere.

```bash
docker image rm beelzebub-demo-client beelzebub-demo-core
```

Before any larger rollout, assign an owner, restrict ingress and egress, set compute and request limits, protect raw logs, define retention and redaction, and test the analyst notification and shutdown procedures.
