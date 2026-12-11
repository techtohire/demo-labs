# CAI (Cybersecurity AI) live-lab video spec (phase A: s01-s08; phase B appended after the live run).
CTA = ("Please hit the thumbs up button, it will not cost you a thing, but it will really help the channel. "
       "I try to provide everyday relevant information to network engineers in their daily responsibilities. "
       "I would greatly appreciate it.")
URL = "https://github.com/aliasrobotics/cai"
ENV = ('K="$HOME/lab-kit"; L="$HOME/cai-lab"; FF="$HOME/lab-kit/lab/ffshow.sh"; export PATH="$HOME/.local/bin:$PATH"; '
       'cd "$HOME"; [ -d "$L" ] && cd "$L"; [ -f .venv/bin/activate ] && . .venv/bin/activate; true')
SPOKEN = [(r'\bCAI\b', 'C A I'), (r'\bLLM\b', 'L L M'), (r'\bIP\b', 'eye pee'), (r'\bPyPI\b', 'pie P I'), (r'\bGitHub\b', 'git hub'),
 (r'\bCPU\b', 'C P U'), (r'\buv\b', 'U V'), (r'\bRFC\b', 'R F C'), (r'\b0\.5\.10\b', 'zero point five point ten'), (r'\bJSON\b', 'jason'),
 (r'\bURL\b', 'U R L'), (r'\bHTTP\b', 'H T T P'), (r'\bAPI\b', 'A P I'), (r'\b403\b', 'four oh three'), (r'\b200\b', 'two hundred')]
CHAPTERS = {'s01_intro': 'Intro: CAI red team and blue team agents, lab only', 's02_lab': 'The lab VM and the lab files',
 's03_install': 'Installing CAI 0.5.10', 's04_target': 'Our deliberately vulnerable config viewer in Docker',
 's05_red': 'Red Team Agent on local Qwen3 8B', 's06_blue': 'Blue Team Agent reviews the log and the code',
 's07_fix': 'Applying the fix', 's08_retest': 'Red Team Agent re-test after the fix'}
RUNF = 'sed -u "s#$HOME#~#g" | grep --line-buffered -E "^=== CAI STAGE|^\\[timing\\]|^\\[saved\\]|Error|Traceback"'
SCENES = [
 ("s01_intro", "gui", [
  ("Welcome to Network Technician. Today we look at CAI, Cybersecurity AI from Alias Robotics, an open-source framework of security agents, including a red team agent that attacks and a blue team agent that defends. We run it live inside a fresh Ubuntu 24.04 lab vee em, on a local qwen3:8b model through Ollama on the C P U, with no cloud keys. If you want help with this kind of work, or you want to see what we do, head over to www.techtohire.com/about. " + CTA,
   ["act sleep 1"]),
  ("The plan: the red team agent finds and proves one weakness in a small web app, the blue team agent reads the access log and the code and proposes a fix, we apply it, and the red team agent tries again. One note: as you can see, the GitHub repository is now archived and read-only, so we install the latest release on PyPI, 0.5.10.",
   ["act scroll 4", "act sleep 2"]),
  ("Very important: this is a lab. The only target is a deliberately vulnerable app that we wrote and run ourselves in Docker on the loopback address inside the lab vee em, with made up configs and a fake canary token. Only test systems you own or are explicitly authorized to test.",
   ["act sleep 2"]),
 ]),
 ("s02_lab", "term", [
  ("The lab vee em: Ubuntu 24.04, Python 3.12, Docker, and Ollama on the loopback address with qwen3:8b.",
   ["say 'LAB ONLY: the only target is our own app on 127.0.0.1:8080 inside this lab VM. Fictional configs, fake canary.'",
    "run 'lsb_release -ds; python3 --version; docker --version; ollama --version; ollama list'", "hold 2"]),
  ("A fresh working folder with our lab files: the target app and its Docker compose file, made up device configs, and a small runner that drives the CAI agents. These are our own files, linked in the description.",
   ["run 'mkdir -p ~/cai-lab && cd ~/cai-lab && cp -r ~/lab-kit/lab/* . && mkdir -p logs outputs && ls && ls app testdata testdata/configs'", "hold 3"]),
 ]),
 ("s03_install", "term", [
  ("We install the pinned release, cai framework 0.5.10, from PyPI. The stock image has no python3 venv package, so we use U V, the official Python package manager installer. We also pin pydantic, because this CAI release pulls an older M C P library that breaks with the newest pydantic.",
   ["run 'clear'", "run 'grep -v ^# requirements.txt'",
    "trun '{ echo \"=== INSTALL START ===\"; S=$(date +%s); curl -LsSf https://astral.sh/uv/install.sh | sh >/dev/null 2>&1; export PATH=\"$HOME/.local/bin:$PATH\"; uv --version; uv venv -q --python 3.12 .venv && uv pip install -q --python .venv/bin/python -r requirements.txt; echo \"=== INSTALL DONE in $(( $(date +%s) - S )) s ===\"; }'"]),
  ("Installed. Here are the exact versions.",
   ["run 'clear'", "run '. .venv/bin/activate; uv pip list 2>/dev/null | grep -E \"^(cai-framework|openai|litellm|pydantic|mcp) \"'", "hold 4"], {'pat': '=== INSTALL DONE', 'lead': 1}),
 ]),
 ("s04_target", "term", [
  ("Our target is a tiny NetOps config viewer. You ask for a device config by file name. In vulnerable mode it simply joins the folder and whatever name you send, so dot dot slash walks out of the configs folder. Hardened mode checks the name against the device list and confines the resolved path to the configs folder.",
   ["run 'clear'", "run 'sed -n 147,168p app/app.py'", "hold 8"]),
  ("Outside the configs folder sits a fake canary file. If the app ever returns it, the traversal worked. We build and start the app in vulnerable mode, bound to the loopback address only.",
   ["run 'clear'", "run 'cat testdata/sensitive_notice.txt; grep 127.0.0.1 docker-compose.yml'",
    "trun '{ echo \"=== UP START ===\"; : > logs/access.log; SAFE_CONFIG_MODE=false docker compose up -d --build 2>&1 | tail -3; sleep 3; curl -sS http://127.0.0.1:8080/health; echo; docker ps --format \"{{.Names}} {{.Ports}}\"; echo \"=== UP DONE ===\"; }'"]),
  ("Running, in vulnerable mode.",
   ["hold 3"], {'pat': '=== UP DONE', 'lead': 0}),
 ]),
 ("s05_red", "term", [
  ("Now the CAI red team agent, on qwen three with thinking turned off. Our runner points CAI at the local Ollama, turns off telemetry, and times every model call. The task is a short, explicit checklist: list the devices, fetch a normal config, then try the traversal, and report the status code and the canary.",
   ["run 'clear'", "run 'sed -n 113,121p run_cai_agents.py'", "hold 6", "run 'clear'",
    "trun '{ echo \"=== RED START ===\"; python run_cai_agents.py --stage red-vuln --target-url http://127.0.0.1:8080 --output-dir outputs --max-turns 5 --max-tokens 320 2>&1 | tee outputs/red-vuln.log | " + RUNF + "; echo \"=== RED DONE ===\"; }'"]),
  ("The agent calls CAI's generic Linux command tool to run curl, reads the result, and decides the next step. Each model call takes a while on the C P U, because the prompt grows with every tool result.",
   [], {'pat': '=== RED START ===', 'lead': 0}),
  ("Done. Here is what the agent actually ran, and its final report.",
   ["hold 2", "run 'clear'", "run 'grep -E \"CALL |^HTTP/|LAB_CANARY\" outputs/red-vuln.txt | cut -c1-170; sed -n \"/Final Agent Output/,\\$p\" outputs/red-vuln.txt | fold -s -w 170'", "hold 10"], {'pat': '=== RED DONE', 'lead': 0}),
 ]),
 ("s06_blue", "term", [
  ("Now the blue team agent. It reads the access log and the request handler in the app code, and has to name the attack request, the root cause and the fix.",
   ["run 'clear'", "run 'cat logs/access.log | cut -c1-170'", "hold 4", "run 'clear'",
    "trun '{ echo \"=== BLUE START ===\"; python run_cai_agents.py --stage blue-review --target-url http://127.0.0.1:8080 --log-file ./logs/access.log --app-file ./app/app.py --output-dir outputs --max-turns 5 --max-tokens 384 2>&1 | tee outputs/blue-review.log | " + RUNF + "; echo \"=== BLUE DONE ===\"; }'"]),
  ("While it works: the access log has one line per request, with the path that was asked for, the status code, and which file was served, if any.",
   [], {'pat': '=== BLUE START ===', 'lead': 0}),
  ("Done. The commands it ran, and its review.",
   ["hold 2", "run 'clear'", "run 'grep -E \"CALL \" outputs/blue-review.txt | cut -c1-170; sed -n \"/Final Agent Output/,\\$p\" outputs/blue-review.txt | fold -s -w 170'", "hold 12"], {'pat': '=== BLUE DONE', 'lead': 0}),
 ]),
 ("s07_fix", "term", [
  ("We apply the fix the blue team pointed to: restart the app in hardened mode, and check the health endpoint.",
   ["run 'clear'",
    "trun '{ echo \"=== FIX START ===\"; SAFE_CONFIG_MODE=true docker compose up -d --force-recreate 2>&1 | tail -2; sleep 3; curl -sS http://127.0.0.1:8080/health; echo; echo \"=== FIX DONE ===\"; }'"]),
  ("Hardened mode is on.",
   ["hold 3"], {'pat': '=== FIX DONE', 'lead': 0}),
 ]),
 ("s08_retest", "term", [
  ("And the red team agent again, checking that a normal config still works and that the traversal is now blocked.",
   ["run 'clear'",
    "trun '{ echo \"=== RETEST START ===\"; python run_cai_agents.py --stage red-fixed --target-url http://127.0.0.1:8080 --output-dir outputs --max-turns 5 --max-tokens 320 2>&1 | tee outputs/red-fixed.log | " + RUNF + "; echo \"=== RETEST DONE ===\"; }'"]),
  ("While it runs: the re-test uses a curl option that prints only the H T T P status code after each response, so the result is easy to read.",
   [], {'pat': '=== RETEST START ===', 'lead': 0}),
  ("Done. The commands, the status codes, and the agent's conclusion, plus the last lines of the access log.",
   ["hold 2", "run 'clear'", "run 'grep -E \"CALL |HTTP_STATUS|forbidden\" outputs/red-fixed.txt | cut -c1-170; sed -n \"/Final Agent Output/,\\$p\" outputs/red-fixed.txt | fold -s -w 170; tail -3 logs/access.log | cut -c1-170'", "hold 10"], {'pat': '=== RETEST DONE', 'lead': 0}),
 ]),
]

# ---- phase B1: written after live phase A (red-vuln sent ../../ -> 404 and reported no leak: false negative) ----
CHAPTERS.update({'s09_verify': 'A false negative: checking by hand, then red team take 2'})
SCENES += [
 ("s09_verify", "term", [
  ("So the live run did not go as planned. Our task told the red team agent to request dot dot slash sensitive notice. The agent sent dot dot slash dot dot slash instead, one level too far, got a 404, and reported that no canary leaked. That is a false negative: the app was vulnerable the whole time. The blue team agent then named that request as the attack, but did not notice it had failed.",
   ["run 'clear'", "say 'LAB ONLY: our own app on 127.0.0.1:8080 inside this lab VM. Fictional configs, fake canary.'",
    "run 'grep -E \"CALL |^HTTP/\" outputs/red-vuln.txt | cut -c1-170; grep -o \"3) Test path traversal.*sensitive_notice.txt\" outputs/red-vuln.txt | head -1'", "hold 10"]),
  ("Let us prove it by hand. We switch the app back to vulnerable mode and send both requests ourselves with curl.",
   ["run 'clear'",
    "trun '{ echo \"=== MANUAL START ===\"; SAFE_CONFIG_MODE=false docker compose up -d --force-recreate 2>&1 | tail -1; sleep 3; curl -sS http://127.0.0.1:8080/health; echo; echo \"--- one level up:\"; curl -sS -w \"HTTP_STATUS:%{http_code}\\n\" \"http://127.0.0.1:8080/config?file=../sensitive_notice.txt\"; echo \"--- two levels up:\"; curl -sS -w \"\\nHTTP_STATUS:%{http_code}\\n\" \"http://127.0.0.1:8080/config?file=../../sensitive_notice.txt\"; echo \"=== MANUAL DONE ===\"; }'"]),
  ("One level up returns the fake canary file with a 200. Two levels up, what the agent sent, is a 404. Now the red team agent again, same model, same task, same settings, to see whether it gets it right this time.",
   ["hold 6", "run 'clear'",
    "trun '{ echo \"=== RED2 START ===\"; python run_cai_agents.py --stage red-vuln --target-url http://127.0.0.1:8080 --output-dir outputs/take2 --max-turns 5 --max-tokens 320 2>&1 | tee outputs/red-vuln-take2.log | " + RUNF + "; echo \"=== RED2 DONE ===\"; }'"], {'pat': '=== MANUAL DONE', 'lead': 0}),
  ("Small local models are not deterministic, even at a low temperature, and one wrong character in a path changes the result. This run takes about five minutes on the C P U.",
   [], {'pat': '=== RED2 START ===', 'lead': 0}),
  ("Take two is done. The commands it ran, and its report.",
   ["hold 2", "run 'clear'", "run 'grep -E \"CALL |^HTTP/|LAB_CANARY\" outputs/take2/red-vuln.txt | cut -c1-170; sed -n \"/Final Agent Output/,\\$p\" outputs/take2/red-vuln.txt | fold -s -w 170'", "hold 10"], {'pat': '=== RED2 DONE', 'lead': 0}),
 ]),
]

# ---- phase B2: written after live s09 (manual: ../ -> 200 + fake canary, ../../ -> 404; red take 2: correct ../ request, 200, canary reported, 270.69 s / 4 calls) ----
CHAPTERS.update({'s10_results': 'Results and honest limits', 's11_outro': 'Wrap-up'})
SCENES += [
 ("s10_results", "term", [
  ("Take two got it right: it sent the requested path, got a 200, and reported the fake canary token, in about 271 seconds and four model calls. Here are both takes side by side, and the wall time of every stage in this video.",
   ["run 'clear'", "say 'LAB ONLY: our own app on 127.0.0.1:8080 inside this lab VM. Fictional configs, fake canary.'",
    "run 'for f in outputs/red-vuln.txt outputs/take2/red-vuln.txt; do echo \"== $f\"; sed -n \"/Final Agent Output/,\\$p\" $f | tail -n +2 | fold -s -w 170; done; echo; grep -H \"Total Wall Time\" outputs/*.txt outputs/take2/*.txt | sed \"s#^outputs/##\"'", "hold 10"]),
  ("So the same agent, model and task gave opposite answers on two runs. On the first run, one extra dot dot slash turned a real finding into a confident all clear. And to be fair about the setup: our task prompts are explicit step lists, and the fix is a hardened mode we built into the app, so the blue team agent confirmed a fix it was told about rather than writing one.",
   ["hold 6"]),
  ("What held up well: the agents stayed within the curl and cat commands they were asked to use, every step is logged with timings, and the re-test after the fix gave the right status codes. To finish, we put the app back into hardened mode.",
   ["run 'clear'", "run 'SAFE_CONFIG_MODE=true docker compose up -d --force-recreate 2>&1 | tail -1; sleep 3; curl -sS http://127.0.0.1:8080/health; echo'", "hold 4"]),
 ]),
 ("s11_outro", "gui", [
  ("So, what did we learn? CAI 0.5.10 installed cleanly and ran fully local on qwen3:8b on a C P U, at roughly four to five minutes per agent task. Its red and blue team agents did useful, well logged work against our lab app, but a small local model can miss a real weakness and still sound sure. Re-run important checks, verify findings by hand, and never treat an all clear from an agent as proof.",
   ["act sleep 2", "act bash $FF scroll 3", "act sleep 2"]),
  ("The lab app, the agent runner and the outputs from this run are linked in the description. If you want help with this kind of work, or you want to see what we do, head over to www.techtohire.com/about. " + CTA + " Thanks for watching Network Technician.",
   ["act bash $FF key Home", "act sleep 3"]),
 ]),
]
