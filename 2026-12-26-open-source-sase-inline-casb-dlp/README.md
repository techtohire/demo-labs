# Open-source SASE lab Ã‚Â· TLS 1.3 inspection, inline CASB and DLP

Compare a direct request with an inspected request to CloudDocs, a local HTTPS workspace. The gateway checks two file operations and several synthetic message formats. No cloud account is needed.

## Prerequisites

Use Bash, Python 3, Docker Engine with the Compose v2 command or newer, and a browser. Tested on Ubuntu 24.04 in WSL. Run the commands from this directory. The first build needs access to Docker Hub and Alpine packages. Keep loopback ports 28761 and 28762 free. Use a dedicated test browser profile and synthetic data only.

## Topology

```text
sase-client  -- TLS 1.3 -->  sase-proxy  -- TLS 1.3 -->  saas-app
                                   |
                                   +-- pinned-app (optional tunnel)
                                   +-- mitmweb on localhost:28762
                                   +-- /logs/sase-alerts.jsonl
```

The explicit proxy listens on port 8080 in the Compose network and localhost:28761 on the host. The client trusts both origin certificates for direct controls and the proxy CA for inspection. The gateway verifies the upstream using the two local certificates. The gateway CA volume stays with the gateway. Startup copies just the public certificate through /public/gateway.pem into the client trust store. Each origin generates its own key at startup. Certificates are short lived. Start fresh after teardown.

## Start and check

```bash
docker compose build
bash up.sh
source tools.sh
dc ps
client ca
client origin
client tls
client direct
client read
client spoof
```

Use the startup script to initialize trust and generate a temporary web password. The direct certificate is self-signed by saas-app. The inspected leaf is issued by mitmproxy. Both reads return 200. Look for TLSv1.3 and compare the two received headers. Only the inspected reads should contain team.example in both fields, including the attempt to supply a different tenant.

## Action and message tests

```bash
client upload direct
client upload
client replace direct
client replace
client post 'Team update'
client post 4111111111111112
client post 4111111111111111
client post 000-12-3456
client post AKIA0000000000000000
client post ghp_$(printf '0%.0s' {1..36})
client post sk_live_$(printf '0%.0s' {1..24})
alerts | tail -1 | python3 -m json.tool
```

- Direct POST /api/upload and PUT /api/files/notes return 201. The mock accepts and discards bytes. Both inspected writes return 403 with a CASB reason.
- POST /api/messages accepts the clean message and the first number with 200. The second number passes Luhn. It and the remaining synthetic strings produce 403 with a DLP reason.
- The proxy may close a speculative upstream connection before sending a request. Filter the origin access log with `dc logs --no-log-prefix saas-app | grep " /api/"` to distinguish request lines from socket diagnostics.
- Each block adds one JSON object to the log. It omits the body. The inspector still contains decrypted content.

## Browser walkthrough

Open http://127.0.0.1:28762 in a browser. Retrieve the temporary password locally with the following command. Keep it off screen during recordings.

```bash
docker inspect --format '{{range .Config.Cmd}}{{println .}}{{end}}' "$(dc ps -q sase-proxy)" | grep '^web_password='
```

Select a files flow and compare Request with Response. Inspect blocked writes and messages. To drive the workspace from a separate disposable browser profile, configure the HTTP proxy for HTTPS destinations as 127.0.0.1 port 28761. Leave loopback addresses outside that proxy. Export the public proxy certificate with the command below and trust it only in a disposable profile with an isolated certificate store. Avoid installing a lab CA system-wide.

```bash
dc exec -T sase-proxy cat /home/mitmproxy/.mitmproxy/mitmproxy-ca-cert.pem > /tmp/clouddocs-lab-ca.pem
```

Visit https://saas-app/ through the proxy. Click Refresh files, Upload sample, Send note and Test DLP. Expect 200, 403, 200 and 403. Close and discard the test profile and remove the exported public certificate when done.

## Pinning and outage

```bash
client reject
client pin
client offline
bypass
client pin
client tls
client post 000-12-3456
```

The first three failures are intentional. Expect curl errors 60 for restricted trust, 90 for a public key mismatch and 7 for an unreachable proxy. HTTP 000 means no HTTP reply. The bypass function applies an anchored ignore_hosts expression for pinned-app:443 and recreates only the gateway. It resets the flow list and web password. The pinned request now succeeds with 200 and CloudDocs remains inspected. The tunnel hides the pinned body from the gateway.

The offline test points just one command at a closed port. It fails closed. A manual direct request illustrates the exposure of a fail-open route. There is no automatic fallback here.

## Automated test and cleanup

For the complete regression test start from a fresh stack with no bypass. The test enables the bypass at the end. To run everything and clean up even on a failed check, use this in a fresh shell from the lab directory.

```bash
( set -e
  bash up.sh
  trap 'bash down.sh' EXIT
  bash test.sh
)
```

For manual cleanup run `bash down.sh`. It runs `docker compose -p sase-casb-dlp-demo down -v --remove-orphans` and counts resources with the lab label. Expect zero containers, networks and volumes. Images remain cached. The scripts reserve this project name for the lab.

## Scope

The mock echoes tenant headers. It does not implement provider identity enforcement. The addon inspects the body on one host and recognizes a small set of text patterns and exact API actions. It does not decode arbitrary file formats, cover every route or enforce network egress. The synthetic key patterns have no authentication value. Keep the ports local and avoid routing regular browsing through this lab.

- [mitmproxy](https://mitmproxy.org/)
- [Addon examples](https://docs.mitmproxy.org/stable/addons/examples/)
- [Options reference](https://docs.mitmproxy.org/stable/concepts/options/)
- [Companion architecture video](https://youtu.be/uY25G6F00wk)
