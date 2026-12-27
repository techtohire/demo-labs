# AI cyber threat briefings with Thales Watcher

Use [Watcher from Thales Group CERT](https://github.com/thalesgroup-cert/Watcher) to turn public security reporting into an analyst-reviewed network patch queue. Northwind Regional Services is fictional. The exercise covers defensive triage using public information. No production assets or credentials are required.

## Architecture

- Chrome → localhost → Watcher (React, Django and REST API) → MySQL.
- Threats Watcher collects RSS and CERT articles. Cyber Watch collects CVEs and ransomware reports. CISA KEV and FIRST EPSS enrich the CVEs before the analyst checks product matches.
- LiteLLM routes the weekly briefing to the configured model. Only use an approved endpoint for public material. A model running on a remote runtime still receives the prompt, even when accessed through a local gateway.
- CertStream handles certificate events, SearXNG supports searches and the screenshot service runs separately. Only the Watcher web port is published. The optional llama.cpp service is behind an inactive Compose profile so it cannot supply a substitute answer.

## 1. Prepare an isolated checkout

Use Bash in Ubuntu 24.04 under WSL, Docker Engine with Compose v5, Git, Python 3, curl and a browser. Allow outbound HTTPS and access to your own Ollama service. Use a private Linux working directory. Run these commands from this lab folder and keep the same shell.

```bash
LAB=$(pwd -P)
umask 077
work=$(mktemp -d "$HOME/watcher-cti.XXXXXXXX")
cd "$work"
docker compose version
docker ps -a > baseline_containers.txt
docker network ls > baseline_networks.txt
docker volume ls > baseline_volumes.txt
docker images --format table > baseline_images.txt
docker image ls --no-trunc -q > baseline_ids
docker network inspect $(docker network ls -q) | grep Subnet
ss -ltn 'sport = :19062'
grep watcher-cti-demo baseline_*.txt || true
git clone --depth 1 https://github.com/thalesgroup-cert/Watcher.git Watcher
cd Watcher
```

Check for overlaps with the upstream 10.10.10.0/24 subnet, existing project resources, published image tags and the chosen port on both Windows and Linux. Use a separate Docker host if the project, subnet or image tags conflict. Change LAB_PORT if needed. The recording used upstream commit 2e4b24e5167ed89918cc3ba35e1a9677d048950a. Published image tags can change.

## 2. Configure and start

Copy the lab variables outside the public directory. Replace the example host and model using your editor. The Ollama URL is the server root without /v1. LLM_MODEL is the bare name from Ollama. Do not put credentials in URLs.

```bash
cp "$LAB/.env.example" ../lab.env
nano ../lab.env
set -a
source ../lab.env
set +a
python3 "$LAB/setup.py"
docker compose config --services
docker compose config --images | tee ../images
docker compose pull
docker compose up -d --no-build
docker compose ps
bash "$LAB/manual.sh"
docker compose exec -T watcher python manage.py migrate
docker compose exec watcher python manage.py createsuperuser
docker compose exec -T watcher python manage.py populate_db
docker compose port watcher 9002
curl -I "http://localhost:$LAB_PORT/"
docker compose exec -T watcher curl -fsSL -o /dev/null -w '%{http_code}\n' https://www.cert.ssi.gouv.fr/avis/feed/
```

Setup derives a private .env from the upstream example, generates both database passwords, the Django secret and a connector encryption key, and installs docker-compose.override.yml. The default project is watcher-cti-demo. Never publish the checkout, full Compose configuration or private .env. The port check should show 127.0.0.1 and your chosen port. Confirm that CertStream has no host binding. A healthy database can take a minute. Wait for a successful migration before creating the account.

The lab changes two hard-coded client timeouts in the disposable web container to 720 seconds. It suppresses automatic per-topic AI calls in the collection job and the model save hook. It leaves manual weekly generation and normal feed processing available. The helper restarts only the lab web service. Repeat manual.sh after container recreation. Stop if its source checks fail and review upstream changes. This is a lab customization. Do not rely on it in production.

## 3. Check the model

Run one small warm-up. Allow the request to finish. Avoid retry loops.

```bash
python3 "$LAB/warm.py"
```

Sign in at http://localhost:19062/#/login or use the port you selected. In Connectors, open Ollama Local → Configuration. Check the URL and the LiteLLM model name, which setup prefixes with ollama_chat/. Enable Default AI. Test once and inspect Deliveries. Check AI fallback order and the model shown on each saved report.

For an OpenAI-compatible alternative, edit the private upstream .env before starting the stack. Set DEFAULT_LLM_PROVIDER=openai, OPENAI_BASE_URL to your approved API root ending in /v1, OPENAI_MODEL to openai/ followed by the served model name and OPENAI_API_KEY to the value required by your service. Clear OLLAMA_MODEL and OLLAMA_API_URL. Select OpenAI in Connectors. Use your service's own single completion check with a timeout of at least 600 seconds instead of warm.py. Use an authenticated, protected connection for non-lab deployments.

## 4. Create and test the rules

In Cyber Watch → Watch rules → New watch rule, create one entry per key in rules.json. Choose CVEs, paste the values as comma-separated keywords and leave Active checked. Include existing records. The terms are alternatives. Check which word actually matched.

| Rule | Inventory | Review |
| --- | --- | --- |
| Northwind Edge | Fortinet firewalls and VPN gateways | Check FortiOS and FortiProxy versions. |
| Northwind Campus | Cisco switches and wireless controllers | Compare IOS XE spelling variants with the inventory. |
| Northwind Remote | Citrix remote access | Start with the longer names and then add NetScaler alone. |

After editing Remote, select **Look in the data collected**. In the recorded run this added CVE-2025-5777. A keyword hit alone cannot establish that a particular deployment is vulnerable.

## 5. Collect and verify

Check Connectors → Scheduled jobs and Threats Watcher → Sources. Allow at least one half-hour collection window plus processing time. A fresh installation may need several minutes to analyze titles. Check the last fetch status and date per feed.

```bash
docker compose exec -T watcher python manage.py shell < "$LAB/collect.py"
docker compose logs --tail 80 watcher
docker compose exec -T watcher python manage.py shell < "$LAB/check.py"
```

The collection helper requests the latest CIRCL feed, backfills eight specified historical CVE Program records for comparison, checks the published ID and state, and runs Watcher's own KEV, EPSS, matching and ransomware functions. It does not assign scores or exploitation flags. Failed historical lookups are skipped. Omit collect.py and use the scheduler alone for a current-feed-only exercise. Record missing sources. HTTP 200 by itself does not guarantee recent, usable articles.

Open Cyber Watch → Matches and the CVEs tab. Select Exploited in the wild. Compare the product, date added, due date, required action and ransomware field with [CISA KEV](https://www.cisa.gov/known-exploited-vulnerabilities-catalog). Federal deadlines have a specific scope. Set local deadlines according to your own policy. Verify the score, percentile and observation date using [FIRST EPSS](https://www.first.org/epss/) and its [example record](https://api.first.org/data/v1/epss?cve=CVE-2024-55591). EPSS estimates exploitation probability over 30 days. The percentile ranks the score. Treat missing scores as unknown.

## 6. Review the briefing and export

Under Threats Watcher → Trends, inspect the articles for a word, then select Generate the report once. Check the weekly attribution, Connectors → Deliveries and service logs. If the attribution says Template (no AI), the result is an article list. Label it as such and proceed manually.

1. Does each claim appear in the original article or advisory?
2. Do the product, affected version and configuration agree?
3. Do the severity and exploitation claims match the vendor, KEV and FIRST evidence?
4. Which relevant matches were omitted? Record accepted claims, corrections, missing sources and omitted CVEs.

Use **Copy for the bulletin** in the CVE details to retain the original fields. Write your findings as plain text and create a standalone HTML report from the same Watcher database.

```bash
nano ../review.txt
python3 "$LAB/report.py" ../review.txt ../Northwind.html
```

Open the file in a browser. It includes the highest-ranked CVE per active rule, product, KEV flag, EPSS probability and percentile, source links, proposed action, attribution and your note. KEV comes first, then descending EPSS within each group. Review the other hits separately. Confirm scope, owner, dates and vendor instructions before distribution. Copy the finished report outside the disposable directory if you want to keep it.

## Expected results and troubleshooting

The recording had 254 sources, 242 HTTP 200 responses, 12 failures, 40 trending words, 345 stored article links, 38 CVEs including eight backfilled records, eight KEV flags, 27 EPSS scores and seven final matches. These are observations from one run. The model service failed to start and Watcher produced a seven-topic template. No AI claims were accepted. Results will vary.

- If the web container restarts, check docker compose logs --tail 60 watcher db_watcher. Confirm the database is healthy, migrations completed and credentials match the initialized volume.
- If access fails, check the host port, effective override and WSL localhost forwarding. Keep the binding on loopback.
- If data is missing, check outbound TLS, HTTP status, feed timestamps and job history. Recheck after enrichment. Review spelling, scope and enabled state for empty matches.
- If AI fails, verify protocol, model prefix, default provider, effective timeout and the server's runtime status. A model list can work while inference fails. Do not label a template as a model answer.
- Use docker compose ps and docker stats --no-stream $(docker compose ps -q) to check load.

## 7. Clean up even after a failed run

From the private Watcher checkout, remove only this lab. The following assumes you checked for image conflicts before pulling. Do not remove images in use by another project.

```bash
docker compose -p watcher-cti-demo down -v
while read -r image; do
  id=$(docker image inspect --format '{{.Id}}' "$image" 2>/dev/null) || continue
  grep -Fxq "$id" ../baseline_ids || docker image rm "$image"
done < ../images
docker ps -a
docker network ls
docker volume ls
docker images --format table
```

Compare identities and states against the saved baselines, ignoring elapsed time. Remove the private secrets and disposable checkout when finished. Keep the public lab separate from all generated credentials and session data.
