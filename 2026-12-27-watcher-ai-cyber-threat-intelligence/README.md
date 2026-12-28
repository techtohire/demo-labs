# Make a weekly security briefing with Thales Watcher

## 1. What is Watcher?

[Thales Watcher](https://github.com/thalesgroup-cert/Watcher) is a free web app whose source code is open to read and change. The Thales Group Computer Emergency Response Team built it. Cyber threat intelligence means using evidence about possible harm to decide what to check or fix. A security operations center handles alerts. A threat intelligence team reads reports and explains what matters to that center.

Here we work for **Northwind Regional Services**, a made-up organization. Can a small team turn public news into a weekly draft and also work out which network devices to check first? These are two separate questions. Watcher answers them on different screens. A person brings the results together.

## 2. What gets installed?

Start with a Windows machine running Windows Subsystem for Linux (WSL) with Ubuntu 24.04. Use Docker Engine inside Ubuntu. Have Docker Compose 5, Git, Python 3, Bash, OpenSSL, curl and a browser ready. Git downloads files. Bash runs commands. Python runs the short lab programs. OpenSSL makes random passwords and curl requests a web page. Allow downloads and outbound web access. Use an isolated training machine and a fresh checkout.

Docker takes an image, a packaged copy of software, and runs it in a separate space called a container. Compose reads a file that lists the containers and how to join them. This lab adds five containers, two networks and two named volumes. A volume is a place to keep files even if a container is replaced. The optional local llama.cpp service stays off. Bring your own approved Ollama server with the requested model available. The lab does not install that server.

## 3. Why these pieces?

| Container | Job | Internal port |
| --- | --- | --- |
| watcher-v2-demo-web | Django runs the app and serves the React browser screens. Watcher also runs timed jobs here. | 9002 |
| watcher-v2-demo-db | MySQL saves articles, rules, matches, scores and briefings. | 3306 for Watcher, 33060 also listed by the image |
| watcher-v2-demo-stream | CertStream sends news of new website certificates for name monitoring. | 8080 |
| watcher-v2-demo-search | SearXNG searches for possible data leaks. | 8080 |
| watcher-v2-demo-shot | Takes pictures for website monitoring. | 8080 |

The last three support other Watcher features. They do not write this report. A port is a numbered door to a program. Each container has its own doors, so several can use 8080. Only the web door opens on the computer, on its local address only.

## 4. Where does it run?

- Windows runs the browser at http://localhost:13002 and hosts Ubuntu through WSL.
- Ubuntu runs Docker. The web, database, stream and search containers share `watcher-v2-demo-net`. Only web and shot share `watcher-v2-demo-screenshots`. The database uses `watcher-v2-demo-data` and `watcher-v2-demo-log`.
- Keep this dated folder in your lab checkout. Keep the upstream checkout beside that checkout or in another private folder. The commands below assume you start in this dated folder. The new checkout goes in your Ubuntu home folder.
- The upstream directory holds `docker-compose.yml`. The setup helper creates `.env` and `docker-compose.override.yml` there. Keep that directory private. Do not commit generated settings, logs or reports.
- Our separate Ollama service ran on a Google Colab L4 graphics chip. Use a reachable base address from inside the web container. Inside a container, localhost refers to that container. Use a protected connection and send only material your provider may receive.

## 5. How does it work?

1. Public response teams publish lists of new stories. Really Simple Syndication (RSS) is a common format for those lists.
2. Watcher reads the feeds and saves links in MySQL. Repeated links share a key. Different links to the same story can still appear.
3. Threats Watcher shows sources and words that appear often. Cyber Watch separately reads flaw records and checks your rules.
4. Ask for a weekly report. Watcher groups selected titles and extracts by topic and gives each a short reference. Its LiteLLM software passes the request to Ollama. A large language model writes a draft from that text. It can guess wrong.
5. Watcher saves the result. Open the linked stories, check the claims, review matching flaws and export a short list of actions.

## Build the lab

Use one Ubuntu shell. Run each line separately. Stop if a step fails. Choose a new folder and check that the project, names and port are unused. On Windows also run `Get-NetTCPConnection -LocalPort 13002 -ErrorAction SilentlyContinue` in PowerShell.

```bash
export LAB="$PWD"
docker version
docker compose -p watcher-v2-demo version
ss -ltn 'sport = :13002'
docker ps --format '{{.Ports}}'
git clone https://github.com/thalesgroup-cert/Watcher "$HOME/Watcher-training"
cd "$HOME/Watcher-training"
git checkout 2e4b24e5167ed89918cc3ba35e1a9677d048950a
```

Read the three example settings in this lab's `.env.example`. Enter your own Ollama base address when prompted, without a version suffix. The prompt hides it. The helper uses Watcher's native Ollama chat route. It generates separate random database passwords, a signing key and a key to protect connector settings. It copies the upstream defaults, replacing settings for this lab. It refuses to overwrite an existing private settings file.

```bash
export LAB_PORT=13002
export LLM_MODEL=qwen4-uncensored:latest
read -rs -p "Ollama base address " OLLAMA_BASE_URL
export OLLAMA_BASE_URL
python3 "$LAB/warm.py"
python3 "$LAB/setup.py"
docker compose -p watcher-v2-demo config --services
docker compose -p watcher-v2-demo pull
docker compose -p watcher-v2-demo up -d --pull never
docker compose -p watcher-v2-demo ps
docker compose -p watcher-v2-demo port watcher 9002
```

The optional warm-up makes one small request. Allow several minutes for a sleeping server. Expect five services, no running llm service and a single published address of `127.0.0.1:13002`. Avoid printing a full merged configuration because it can reveal passwords.

Read manual.sh and timeouts.sh before running them. They edit only the disposable running web container. They suppress automatic drafts for individual topics and breaking news, extend both the main request and the connector test to 720 seconds, then restart web. The web server allows 900 seconds. The fallback wait alone cannot change either request. Regular scheduled jobs, including the weekly schedule, still exist. Repeat the changes if you replace the container. Stop on any failed code check. Image tags can change independently of the Git revision.

```bash
bash "$LAB/manual.sh"
docker compose -p watcher-v2-demo exec -T watcher python manage.py migrate
docker compose -p watcher-v2-demo exec watcher python manage.py createsuperuser
docker compose -p watcher-v2-demo exec -T watcher python manage.py populate_db
docker compose -p watcher-v2-demo exec -T watcher getent hosts www.cert.ssi.gouv.fr
docker compose -p watcher-v2-demo exec -T watcher curl -Ls -o /dev/null -w '%{http_code}\n' https://www.cert.ssi.gouv.fr/feed/
```

Migrate prepares the tables. Choose a unique administrator password at the prompt. The video used a random password passed privately to the same command. Populate loads source addresses and groups. Look for a resolved address, then web status 200.

## Sign in and collect evidence

Open http://localhost:13002 in a light browser. Sign in. Use Connectors and search for Ollama. Test the Ollama Local card. Local is the card name. It uses the address from setup. Check for a working result naming `ollama_chat/qwen4-uncensored:latest`. Select Default AI on this card. Do not open or share connector settings on camera.

Read feeds.py, collect.py and check.py first. In each command, the input arrow supplies a short program to Watcher's Python shell. The second arrow saves error messages privately. Wait for each command to finish. You can also use the small run.sh wrapper with feeds, collect or check as its one argument.

```bash
docker compose -p watcher-v2-demo exec -T watcher python manage.py shell < "$LAB/feeds.py" 2>news.log
docker compose -p watcher-v2-demo exec -T watcher python manage.py shell < "$LAB/collect.py" 2>records.log
docker compose -p watcher-v2-demo exec -T watcher python manage.py shell < "$LAB/check.py"
```

Threats Watcher → Sources shows the latest result for each feed. Filter Last fetch to Failing. A 403 means access was refused. Zero can mean no web reply. A 520 indicates a problem returning a usable reply. Keep a list of gaps. A successful request does not promise any new stories. The name finder in the web container looks for names in titles. It does not write the report.

The second program requests current flaws. It also looks up eight older examples from the public CVE Program so you can practice on known cases. It checks each identifier and publication state before saving it. These examples are historical, even if they appear new in this database. It then requests exploitation and prediction data, checks existing rules and refreshes public ransomware reports. Ransomware is software used to hold data for payment.

## Make the three rules

In Cyber Watch open Watch rules. Add a rule. Use the exact name and list from rules.json, one keyword per line. Choose CVEs, keep Active on and check earlier records too. Leave exceptions empty. Select Create. Repeat for each group.

- Northwind Edge covers the firewall and virtual private network gateway, which control traffic and remote connections.
- Northwind Campus covers switches joining local devices and the controllers that run the wireless network.
- Northwind Remote covers the gateway staff use to reach work services. ADC means application delivery controller.

Open Matches and check the actual words found. A vendor name alone can match an unrelated product. A missing alias can hide a relevant one. These rules search vulnerability records. They do not filter the news supplied to the weekly writer.

## Check the evidence

A Common Vulnerabilities and Exposures (CVE) number is a shared name for a flaw. Compare the affected version and feature in the [public record](https://www.cve.org/CVERecord?id=CVE-2024-55591) with the device list.

- Common Vulnerability Scoring System (CVSS) describes technical severity. Read the version and source of the rating.
- The [Cybersecurity and Infrastructure Security Agency](https://www.cisa.gov/known-exploited-vulnerabilities-catalog?field_cve=CVE-2024-55591) lists Known Exploited Vulnerabilities (KEV). A match means there is evidence of real use. It says nothing about a particular device being compromised.
- The [Exploit Prediction Scoring System](https://api.first.org/data/v1/epss?cve=CVE-2024-55591) (EPSS) estimates the chance of observing exploitation in the next 30 days. Multiply by 100 for percent. Percentile compares scores. Check the date. Missing scores stay unknown.

## Write and check the briefing

In Threats Watcher open Trends and choose Generate the report once. Allow time for the model to wake up. Read the weekly report. In this revision Watcher takes up to seven recent topics and considers up to ten links per topic saved in the last 30 days. It selects up to five different texts per topic. Titles and short extracts share a size limit. Weekly is the schedule. Check publication dates separately.

- Run check.py again. Confirm a weekly_summary row and a successful Ollama event for the exact requested model. A successful test alone is insufficient. Stop if the result says Template or another model.
- Open the cited links. Check the date, product, affected versions, evidence of harm and recommended action. Mark missing support. Do not assume the model read the full story.
- Compare the draft with Matches. Check which systems are exposed and who owns them. Record what to check first, what is uncertain and when to review it.

## Export

Write a brief private review in review.txt using a text editor. Read report.py. It checks the model and ranks active matches with KEV first and higher EPSS next. It keeps one per rule and breaks ties by identifier. This is a starting order. The suggested actions are lab guidance written for these three rule names. They come from the helper, separate from the weekly draft.

```bash
python3 "$LAB/report.py" review.txt report.html
```

Open report.html locally. Expect ranked entries, public links, your note and the model name. Keep the report private. Check every action against current vendor instructions before using it.

### Recorded example

The first news run checked 254 sources, analyzed 3,037 titles and saved 613 links tied to 88 terms. Eight requests returned 403, one returned 520 and one failed to connect. Background checks may change the totals. Cyber Watch held 38 alert records, eight marked as exploited and ten with scores from EPSS. There were six matches across three rules. The weekly job used seven topics and had no CVE identifiers in the text it sent. It returned five groups. The match list therefore mattered even after a successful draft.

For CVE-2024-55591, Watcher showed 9.6 and the [National Vulnerability Database](https://nvd.nist.gov/vuln/detail/CVE-2024-55591) showed a 9.8 base score. Record both sources. Compare affected releases and check the vendor guidance. Watcher rounded the prediction to 96 percent. The [public score](https://api.first.org/data/v1/epss?cve=CVE-2024-55591&date=2026-12-27) was 0.96099. The percentile was 0.99875.

We checked a [Bristol school service report](https://blog.bushidotoken.net/2026/12/uk-cybercrime-journal-bristol-school.html) and a [public safety survey article](https://www.securitymagazine.com/articles/102802-73-in-public-safety-worry-personnel-inappropriately-access-sensitive-data). An article published in December described activity in September. Concern about access in a survey does not establish misuse. Keep proposed deadlines separate from approved policy.

## When something fails

Check `docker compose -p watcher-v2-demo ps` and the port command above. Wait while health checks are starting. A container without a check may only say running. Inspect logs privately. If the site opens but feeds are empty, repeat the name and web checks. A scheduled feed run can already be in progress. Let it finish. If scores are missing, check records.log and the dated public entry. If no rule matches, verify scope, spelling and the option to scan older entries. If the model fails, check the address from the container, model name, timeout changes and Default AI. Avoid repeated warm-up calls.

## Remove this disposable lab

Save needed notes first. From the private checkout run the following only when you want to erase the lab database.

```bash
docker compose -p watcher-v2-demo down -v
unset OLLAMA_BASE_URL LLM_MODEL LAB_PORT
```

This removes the project's containers, networks and volumes. It leaves images, the checkout and your local files. Delete the private settings file, temporary credentials and unneeded logs from your training folder. Keep the public lab files for next time.
