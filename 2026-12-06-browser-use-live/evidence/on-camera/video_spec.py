# Browser Use live-lab video spec (phase A: s01-s06; phase B appended after the live run).
CTA = ("Please hit the thumbs up button, it will not cost you a thing, but it will really help the channel. "
       "I try to provide everyday relevant information to network engineers in their daily responsibilities. "
       "I would greatly appreciate it.")
URL = "https://github.com/browser-use/browser-use"
ENV = ('K="$HOME/lab-kit"; L="$HOME/browseruse-lab"; FF="$HOME/lab-kit/lab/ffshow.sh"; export PATH="$HOME/.local/bin:$PATH"; export ANONYMIZED_TELEMETRY=false; '
       'cd "$HOME"; [ -d "$L" ] && cd "$L"; [ -f .venv/bin/activate ] && . .venv/bin/activate; [ -f .admin_pw ] && export ROUTER_ADMIN_PASSWORD="$(cat .admin_pw)"; true')
SPOKEN = [(r'\bLLM\b', 'L L M'), (r'\bIP\b', 'eye pee'), (r'\bPyPI\b', 'pie P I'), (r'\bGitHub\b', 'git hub'), (r'\bCPU\b', 'C P U'),
 (r'\buv\b', 'U V'), (r'\bRDP\b', 'R D P'), (r'\bNAT\b', 'nat'), (r'\bTCP\b', 'T C P'), (r'\bJSON\b', 'jason'), (r'\bURL\b', 'U R L'),
 (r'\bAPI\b', 'A P I'), (r'\b1\.0\.9\b', 'one point oh point nine'), (r'\bHTTP\b', 'H T T P'), (r'\bUI\b', 'U I')]
CHAPTERS = {'s01_intro': 'Intro: an AI agent that drives a real browser, lab only', 's02_lab': 'The lab VM and the lab files',
 's03_install': 'Installing Browser Use 1.0.9 and Chromium', 's04_console': 'Our synthetic router console and the task',
 's05_agent': 'Live agent run on local Qwen3 8B', 's06_after': 'Checking the result: rules and audit log'}
RUNF = 'sed -u "s#$HOME#~#g" | grep --line-buffered -E "^\\[llm\\]|step [0-9]+:|completed in|AGENT RUN SUMMARY|total_wall_s|llm_call_count|password_leaked|rdp_3389_disabled|only_rdp_3389_changed|final_result|Error|Traceback" | cut -c1-230'
SCENES = [
 ("s01_intro", "gui", [
  ("Welcome to Network Technician. Today we look at Browser Use, a popular open-source library that lets an A I agent drive a real web browser: it reads the page, decides what to click or type, and acts. We run it live inside a fresh Ubuntu 24.04 lab vee em on a local qwen3:8b model through Ollama on the C P U, with no cloud keys. If you want help with this kind of work, or you want to see what we do, head over to www.techtohire.com/about. " + CTA,
   ["act sleep 1"]),
  ("The job is a classic one for network engineers: log in to a router web console, find the port forward that exposes R D P to the internet, and disable it, without the model ever seeing the admin password.",
   ["act scroll 4", "act sleep 2"]),
  ("This is a lab. The router console is a small synthetic app that we wrote and run ourselves on the loopback address inside the lab vee em, with made up rules and documentation addresses. The browser is only allowed to visit that address.",
   ["act sleep 2"]),
 ]),
 ("s02_lab", "term", [
  ("The lab vee em: Ubuntu 24.04, Python 3.12, Firefox, and Ollama on the loopback address with qwen3:8b.",
   ["say 'LAB ONLY: the only target is our own synthetic router console on 127.0.0.1:8088 inside this lab VM.'",
    "run 'lsb_release -ds; python3 --version; firefox --version 2>/dev/null; ollama --version; ollama list'", "hold 2"]),
  ("A fresh working folder with our lab files: the synthetic router console, its made up rules, the agent runner, and a few small helpers. These are our own files, linked in the description.",
   ["run 'mkdir -p ~/browseruse-lab && cd ~/browseruse-lab && cp -r ~/lab-kit/lab . && ls lab lab/fixtures lab/live'", "hold 3"]),
 ]),
 ("s03_install", "term", [
  ("We install the pinned release, Browser Use 1.0.9, from PyPI. The stock image has no python3 venv package, so we use U V, the official Python package manager installer. Then Playwright downloads its own Chromium build, because this Browser Use release does not accept the snap Chromium.",
   ["run 'clear'", "run 'cat lab/requirements.txt'",
    "trun '{ echo \"=== INSTALL START ===\"; S=$(date +%s); curl -LsSf https://astral.sh/uv/install.sh | sh >/dev/null 2>&1; export PATH=\"$HOME/.local/bin:$PATH\"; uv --version; uv venv -q --python 3.12 .venv && uv pip install -q --python .venv/bin/python -r lab/requirements.txt && .venv/bin/playwright install chromium 2>&1 | grep -E \"downloaded|Chrom\" | sed \"s#$HOME#~#g\" | cut -c1-120 | tail -3; echo \"=== INSTALL DONE in $(( $(date +%s) - S )) s ===\"; }'"]),
  ("Installed. Here are the exact versions.",
   ["run 'clear'", "run '. .venv/bin/activate; uv pip list 2>/dev/null | grep -E \"^(browser-use|playwright|httpx) \"'", "hold 4"], {'pat': '=== INSTALL DONE', 'lead': 1}),
 ]),
 ("s04_console", "term", [
  ("We start the synthetic router console on the loopback address, port 8088. Our start script makes a fresh random admin password for this run and keeps it in a private file. It is never printed and never sent to the model.",
   ["run 'clear'", "run 'bash lab/live/start_console.sh'", "hold 3"]),
  ("Here is the inbound nat table, before the agent runs. Six port forwards, and the third one is the problem: legacy R D P on T C P 3389, open to any source address.",
   ["run 'clear'", "run 'bash lab/live/rules.sh'", "hold 8"]),
  ("And this is the task we give the agent: log in with a secret placeholder for the password, print the nat table, find the rule that exposes R D P on port 3389, click its disable button once, print that row, and finish. It is a step by step task, which a small local model needs.",
   ["run 'clear'", "run 'sed -n 47,60p lab/run_agent.py | cut -c1-190'", "hold 10"]),
  ("Two safety settings in the runner: the browser is only allowed to visit the loopback address, and the password goes in through Browser Use sensitive data, so the model only sees a placeholder name. The runner also checks every request to the model for the real password.",
   ["run 'clear'", "run 'grep -n -E \"allowed_domains|sensitive_data|reasoning_effort|secret_leaked_in_request\" lab/run_agent.py | cut -c1-170'", "hold 6"]),
 ]),
 ("s05_agent", "term", [
  ("Now the live run, with Chromium in headless mode and thinking turned off for qwen three. We show only the model call lines, the agent steps, and the summary.",
   ["run 'clear'",
    "trun '{ echo \"=== AGENT START ===\"; python lab/run_agent.py --target-url http://127.0.0.1:8088 --max-steps 8 --metrics-out out/agent_metrics.json 2>&1 | tee out/agent_run.log | " + RUNF + "; echo \"=== AGENT DONE ===\"; }'"]),
  ("While it works: every model call line shows the latency, the prompt size, whether any thinking came back, and whether the real password appeared in the request. Each step, the agent writes a few lines of Python that drive the browser.",
   [], {'pat': '=== AGENT START ===', 'lead': 0}),
  ("The agent run is done.",
   ["hold 6"], {'pat': '=== AGENT DONE', 'lead': 0}),
 ]),
 ("s06_after", "term", [
  ("We do not just trust the agent's summary. Here is the nat table again, straight from the console A P I.",
   ["run 'clear'", "run 'bash lab/live/rules.sh'", "hold 8"]),
  ("And the console's own audit log: who logged in, how, and which rule changed.",
   ["run 'clear'", "run 'bash lab/live/audit.sh | cut -c1-170'", "hold 8"]),
 ]),
]

# ---- phase B: written after the live phase A run (4 calls, 4 steps, 236 s; only nat-rdp-3389 changed; no password leak) ----
CHAPTERS.update({'s07_results': 'Results and honest limits', 's08_ui': 'The router console in Firefox, after the change', 's09_outro': 'Wrap-up'})
SCENES += [
 ("s07_results", "term", [
  ("So the live run: four model calls and four agent steps in about 236 seconds on the C P U, almost all of it waiting for qwen three. The first call alone took about 138 seconds, because the prompt starts with the full Browser Use instructions. No thinking came back, and the real password never appeared in any request to the model.",
   ["run 'clear'", "say 'LAB ONLY: our own synthetic router console on 127.0.0.1:8088 inside this lab VM.'",
    "run 'grep -o \"^\\[llm\\] call #[0-9]* status=[0-9]* latency=[0-9.]*s prompt_tok=[0-9]* completion_tok=[0-9]* reasoning=[A-Za-z]* secret_leaked=[A-Za-z]*\" out/agent_run.log; grep -E \"completed in\" out/agent_run.log | cut -c1-120'", "hold 8"]),
  ("What the agent actually did: it opened a new tab and then also called go to U R L, logged in with the secret placeholder, read the R D P row, clicked disable once, read the row again, and finished. The result checks in the runner agree with the console: only that one rule changed.",
   ["run 'clear'", "run 'grep -E \"step [0-9]+:\" out/agent_run.log | sed \"s/^INFO *//\" | cut -c1-170; grep -A16 \"AGENT RUN SUMMARY\" out/agent_run.log | grep -E \"leaked|rdp_3389|only_rdp|final_result\"'", "hold 10"]),
  ("To be fair about how hard this was: our task spells out every step, the rule I D literally contains r d p 3389, and the page gives each button a clean data attribute. That is how you get a small local model to do reliable browser work today. A real vendor console with a messier page would need a bigger model, more steps, and a human check before any change.",
   ["hold 6"]),
 ]),
 ("s08_ui", "gui", [
  ("Here is the console's read only status page in Firefox. The R D P jump host forward is now disabled, the other rules are untouched, and the audit log at the bottom shows the login and the change, made through the web U I.",
   ["act sleep 2", "act bash $FF scroll 5", "act sleep 3", "act bash $FF scroll 5", "act sleep 2"]),
 ]),
 ("s09_outro", "gui", [
  ("So, what did we learn? Browser Use 1.0.9 ran fully local with qwen3:8b and a headless Chromium on a C P U, logged in without ever showing the password to the model, and made exactly one correct change in about four minutes. Keep the browser on an allow list, keep secrets out of the prompt, and verify the result from the device itself, not from the agent's summary.",
   ["act sleep 2", "act bash $FF scroll 3", "act sleep 2"]),
  ("The router console, the agent runner, the helpers and the logs from this run are linked in the description. If you want help with this kind of work, or you want to see what we do, head over to www.techtohire.com/about. " + CTA + " Thanks for watching Network Technician.",
   ["act bash $FF key Home", "act sleep 3"]),
 ]),
]
