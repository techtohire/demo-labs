# From security feeds to a reviewed Watcher briefing

This disposable lab uses [Thales Group CERT Watcher](https://github.com/thalesgroup-cert/Watcher). Northwind Regional Services is fictional. The alerts come from public services. The exercise includes historical vulnerabilities so a quiet news day still allows comparison with real records.

## Architecture

Chrome on localhost reaches Watcher's React interface and Django REST API through loopback port 23002. MySQL stores posts, rules and matches. CertStream supplies certificate events and SearXNG supports searches. The screenshot service shares a separate network with Watcher alone. These services have no host port. The default network is watcher-demo-net with Docker-assigned addresses.

Public feeds ? article links and trends ? manually requested weekly draft through LiteLLM and Ollama ? analyst review. In parallel, Cyber Watch combines CVE records with KEV and EPSS and checks product rules. Ransomware reports provide additional context. The report joins the analyst's review with ranked rule matches. A weekly digest is never proof of inventory coverage.

## Requirements and setup

Use Bash on Ubuntu with Git, Python 3, Docker Engine and recent Compose with !override and !reset support. Allow outbound DNS and HTTPS, registry access and a reachable model server. Use a disposable directory and several GB of free space. Check that port 23002 and the watcher-demo names are unused. On WSL check Windows listeners as well as ss -ltn and docker ps. Run these commands one at a time from this dated folder.

```bash
export LAB="$PWD"
cd ..
git clone https://github.com/thalesgroup-cert/Watcher.git Watcher-upstream
cd Watcher-upstream
git checkout 2e4b24e5167ed89918cc3ba35e1a9677d048950a
```

Use the supplied .env.example as a guide for exported variables. Use a private trusted network or a protected endpoint. Keep credentials out of history and source control. Use the native Ollama root URL without /v1. The model must be installed on that server.

```bash
export OLLAMA_API_URL=http://host.example:11434
export LLM_MODEL=qwen4-uncensored:latest
export LAB_PORT=23002
python3 "$LAB/setup.py"
docker compose -p watcher-demo config --services
docker compose -p watcher-demo pull
docker compose -p watcher-demo up -d
bash "$LAB/manual.sh"
docker compose -p watcher-demo ps
docker compose -p watcher-demo port watcher 9002
```

Setup creates a private .env with fresh passwords and keys and copies the override. Avoid printing expanded Compose configuration. The local model is excluded by profile. The manual helper changes only the running lab container to suppress automatic per-topic calls and extend primary and test timeouts to 720 seconds, then restarts Watcher. Gunicorn allows 900 seconds. Reapply after recreation. Published images can change independently of the checkout. Stop if the helper detects incompatible code.

Wait for healthy services before continuing.

```bash
docker compose -p watcher-demo exec -T watcher python manage.py migrate
docker compose -p watcher-demo exec watcher python manage.py createsuperuser
docker compose -p watcher-demo exec -T watcher python manage.py populate_db
docker compose -p watcher-demo exec -T watcher getent hosts www.cert.ssi.gouv.fr
docker compose -p watcher-demo exec -T watcher curl -Ls -o /dev/null -w '%{http_code}' https://www.cert.ssi.gouv.fr/feed/
```

Sign in at http://localhost:23002. Under Connectors check Ollama Local and the AI order. Setup adds the LiteLLM ollama_chat/ prefix for Watcher only. An OpenAI-compatible connector instead uses the server's /v1 base, model identifier and provider key. Keep that configuration private. Use one provider for this exercise and keep llama.cpp off.

## Collect and match

In Cyber Watch open Watch rules. Create each name from rules.json, select CVEs, paste its comma-separated terms and confirm it is active. The edge team covers firewalls and VPNs, campus covers switching and wireless, and remote access covers gateways. Avoid generic terms like gateway alone.

```bash
bash "$LAB/run.sh" feeds
bash "$LAB/run.sh" collect
bash "$LAB/run.sh" check
```

The feed job can take several minutes. During recording we ran both collection helpers in the background and captured their logs. The news run checked 254 feeds and stored 593 links. Eleven sources failed, including forbidden responses, one server error and one failed connection. Inspect source statuses, dates and article links in Threats Watcher. A failed feed is a coverage gap. The recorded snapshot contained 37 CVEs and one other advisory, with eight KEV flags, ten prediction scores and 100 victim records. The second command requests current records, backfills selected published CVE Program records, updates KEV and EPSS, evaluates active rules and requests ransomware data. Counts vary. Inspect matched keywords. Add NetScaler to the remote rule and use Look in the data collected to check earlier records. Validate broad matches against product and version.

Compare [CISA KEV](https://www.cisa.gov/known-exploited-vulnerabilities-catalog?field_cve=CVE-2024-55591), [FIRST data](https://api.first.org/data/v1/epss?cve=CVE-2024-55591) and the [vendor advisory](https://fortiguard.fortinet.com/psirt/FG-IR-24-535). Check dates, required action and ransomware evidence. CVSS describes severity. [EPSS](https://www.first.org/epss/) estimates exploitation over the next 30 days. Percentile describes relative rank. A missing score remains unknown.

## Generate and verify

```bash
python3 "$LAB/warm.py"
```

Allow three to six minutes for a cold start. Test the connector, then choose Generate the report in Threats Watcher once. Wait for completion. Run the check command again. Inspect the weekly model field and the corresponding successful AI delivery. Reject a template, another model or a failed call. Check each cited page, date, product, version and impact. Separate evidence from inference. Compare against the complete rule queue for omissions.

Save a short human review in ../review.txt with supported claims, corrections, missing items and next steps.

```bash
python3 "$LAB/report.py" ../review.txt ../Northwind.html
```

Keep LLM_MODEL exported when building the report. Open the HTML locally. Expect one leading record per matching rule, KEV first then descending EPSS, with source links and a review note. Confirm applicability, owner and deadline before sharing. Never treat a keyword as evidence of compromise.

## Troubleshooting and removal

Check port mapping and health first. Inspect logs privately because they may contain addresses. Empty results can mean a pending job, DNS failure, blocked feeds, overly narrow keywords or a scope mismatch. Check the request timeout, provider prefix and model availability on AI errors. Avoid repeated startup requests.

```bash
docker compose -p watcher-demo logs --tail 30 watcher
docker compose -p watcher-demo restart watcher
docker compose -p watcher-demo down -v
```

The last command deletes this lab's database. Remove the generated .env and private exports when finished. Keep production credentials separate, restrict access, use TLS and review what data may leave your network.
