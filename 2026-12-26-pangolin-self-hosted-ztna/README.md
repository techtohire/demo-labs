# Self-hosted ZTNA with Pangolin

This local exercise uses [Pangolin](https://github.com/fosrl/pangolin) to protect a branch inventory page. An SSH-style banner provides a second, raw TCP test. The banner has no shell, accounts or SSH implementation.

## Topology

```text
Browser on loopback
  HTTPS gate.lab.test or app.lab.test  →  Traefik  ↔  Pangolin
  TCP 127.0.0.1:22222                  →  Traefik
                                           │
                                  Gerbil (WireGuard)
                                           ↑  Newt dials out
                                      Newt connector
                                      /            \
                               web:80              ssh:22
```

| Network | Nodes |
| --- | --- |
| edge, 10.64.1.0/24 | Pangolin .10, Gerbil and Traefik .20, visitor .30, Newt .40 |
| site, 10.64.2.0/24, internal | web .10, ssh .11, Newt .20 |
| Organization address pool | 10.65.0.0/20 |

Traefik shares Gerbil's network namespace. Newt connects to the dashboard API over HTTP on the isolated lab bridge and establishes WireGuard to Gerbil on UDP 51820. There is no host UDP mapping. The visitor has only the edge network. Use it for direct reachability tests because the Docker host can have privileged access to its own bridges.

## Before starting

Use a disposable Linux lab or Ubuntu 24.04 in WSL 2 with Docker Engine, Compose v2 or newer, WireGuard kernel support, Bash, OpenSSL, curl, netcat-openbsd and a browser. Use a shell with access to Docker. Internet access is required to fetch the images and the Badger plugin. See the [installation guide](https://docs.pangolin.net/self-host/manual/manual-install) for upstream context.

These versions reproduce the demonstration. Keep this lab local. It uses the default Traefik certificate, a plaintext connector bootstrap on the Docker bridge, a local database and demo-only identities. No ACME resolver is installed. Traefik may log a missing resolver for Pangolin's generated HTTPS route. Use valid certificates and a secured connector endpoint for real deployments.

1. Confirm the listed networks are free and no prior project named `pangolin-ztna-demo` exists. Check both WSL and Windows for listeners on 80, 443 and 22222. Stop here if there is a conflict. Do not replace an existing deployment.
2. Map `gate.lab.test` and `app.lab.test` to `127.0.0.1` for the browser. A temporary Chromium profile with `--host-resolver-rules="MAP *.lab.test 127.0.0.1"` works. Use a fresh profile and accept the local certificate only for these test hosts. Curl examples use explicit resolution.
3. From this folder, use one Bash session. Save the baseline outside the lab and create the disposable configuration.

```bash
baseline=$(mktemp -d)
inventory() {
  docker ps -a --format '{{.Names}}' | sort > "$1/containers"
  docker network ls | sort > "$1/networks"
  docker volume ls | sort > "$1/volumes"
}
inventory "$baseline"
source tools.sh
prepare
dc up -d pangolin gerbil traefik
dc up -d web ssh visitor
dc ps
dc logs gerbil | grep 'WireGuard interface'
dc logs traefik | grep 'Plugins loaded'
```

Expect a healthy Pangolin service, a configured wg0 and a healthy Traefik. The state volume holds the database. The generated configuration lives outside this folder. Avoid printing expanded Compose configuration, inspecting container environments or sharing unfiltered logs.

## Register the branch

1. Open `https://gate.lab.test`. In a private terminal, run `dc logs --no-log-prefix pangolin | grep '^Token:'`. Use the displayed value promptly on the initial setup page. Choose disposable administrator credentials. Sign in and create **Branch Lab** with its suggested subnet.
2. In **Sites**, add **Private Site** using **Newt Tunnel**. Keep the generated connector values private. Save the site and run `connect_site` in your original shell. Enter the ID and secret at the hidden prompts. Docker DNS resolves the internal endpoint.
3. Wait for **Online** and refresh Sites. Check `dc logs newt | grep 'established successfully'`. To verify a recent handshake with wireguard-tools installed, run the following on the Docker engine host.

```bash
pid=$(docker inspect -f '{{.State.Pid}}' "$(dc ps -q gerbil)")
sudo nsenter -t "$pid" -n wg show wg0 | grep -E 'handshake:|transfer:'
```

## Create and test both routes

In **Resources**, add **Branch Inventory** as an HTTPS resource. Use subdomain `app` under `lab.test`. Choose **Private Site**, HTTP, host `web`, port 80. Select **Add Target**, then **Create Resource**. Under **Authentication**, keep **Use Platform SSO** enabled. Check for **Protected**. Leave the default Member role and direct user grants off the allow list.

Create **SSH Banner** as a raw TCP resource with external port 22222 and target **Private Site**, host `ssh`, port 22. The entry point is already defined. Ignore the generic port publishing suggestion in the UI. Raw TCP has no browser login. Use service-level authentication for an actual SSH server.

```bash
docker exec "$(dc ps -q newt)" wget -qO- http://web | grep Warehouse
docker exec "$(dc ps -q newt)" nc ssh 22
nc -w 4 127.0.0.1 22222
```

Expect Warehouse 04 and the same SSH-2.0-PrivateSite_Lab banner on both TCP paths.

## Verify identity and authorization

```bash
curl -ksSL --resolve app.lab.test:443:127.0.0.1 \
  --resolve gate.lab.test:443:127.0.0.1 \
  -o /dev/null -D - https://app.lab.test | grep -iE '^HTTP|^location:' | cut -d '?' -f1
```

Expect HTTP 302 to the gateway authentication route followed by the login page's HTTP 200. A fresh browser should show **Authentication Required**, with no inventory content.

1. In **Users**, create two internal invitations with the **Member** role. With SMTP disabled, use the one-time invitation links privately in separate browser profiles to register both accounts.
2. In **Roles**, add **Application Users**. In **Users → Manage**, change only the first user to that role and save access controls.
3. In **Branch Inventory → Authentication**, allow **Application Users** under Roles and save. Keep the Users field empty.
4. Open `https://app.lab.test` in a fresh private session and sign in as the first user. Expect **Branch inventory** and **Warehouse 04**. Close the whole private session before testing the other identity. The second account should see **Access Denied**.
5. Return the first account to **Member** and reload the app. Expect denial. Restore **Application Users** and revisit the original URL. The page should return. Administrators have implicit access, so test with ordinary accounts.

## Verify isolation and the tunnel dependency

```bash
ports
for net in edge site; do
  docker network inspect "pangolin-ztna-demo_$net" \
    -f '{{range .Containers}}{{println .Name .IPv4Address}}{{end}}'
done
docker exec "$(dc ps -q visitor)" wget -T 3 -O- http://10.64.2.10
docker exec "$(dc ps -q visitor)" nc -w 3 10.64.2.11 22
echo "TCP exit status $?"
dc stop newt
```

Only Gerbil should have host mappings, all on loopback. An exposed container port such as 80/tcp without a host mapping is private. Both direct probes should time out or fail with a nonzero status. Reload the authorized page with Newt stopped. Expect a timeout or gateway error. Run `dc start newt`, wait for the tunnel and reload again.

## Troubleshooting

- A used setup link returns to login. During first setup, read the current token in a private terminal.
- To reproduce a connector error, run `NEWT_SECRET=$(openssl rand -hex 20) dc up -d --force-recreate newt`. Check for HTTP 400 in the Newt logs. Restore with `dc up -d --force-recreate newt` in the shell holding the original credentials.
- A misspelled hostname such as `missing.lab.test` in the web target can give HTTP 502. Check the target from Newt, restore `web` and reload. In this release, saving Proxy settings can also report a null headers validation error even when the target changed. Reopen Proxy and verify the actual response.
- Try `curl -ki --resolve unknown.lab.test:443:127.0.0.1 https://unknown.lab.test` for a 404 from a hostname with no router.
- If an anonymous request succeeds, inspect Platform SSO. For unexpected authorization, inspect both direct grants and the assigned role.

## Cleanup

Run this even after an interrupted exercise. In a new shell, source `tools.sh` first. The inventory comparison uses the original shell's baseline path.

```bash
teardown
after=$(mktemp -d)
inventory "$after"
diff -ru "$baseline" "$after"
docker ps -aq --filter label=lab=pangolin-ztna-demo
docker network ls -q --filter label=lab=pangolin-ztna-demo
docker volume ls -q --filter label=lab=pangolin-ztna-demo
```

Expect no differences and no matching IDs. Close the disposable browser profiles and remove any temporary name mappings. Keep runtime files and credentials out of source control.
