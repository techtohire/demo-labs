# Aider live-lab video spec, long format (phase A: s01-s08; later phases appended after each live run).
CTA = ("Please hit the thumbs up button, it will not cost you a thing, but it will really help the channel. "
       "I try to provide everyday relevant information to network engineers in their daily responsibilities. "
       "I would greatly appreciate it.")
URL = "https://github.com/Aider-AI/aider"
ENV = ('K="$HOME/lab-kit"; L="$HOME/aider-lab"; FF="$HOME/lab-kit/lab/ffshow.sh"; export PATH="$HOME/.local/bin:$PATH"; export OLLAMA_API_BASE=http://127.0.0.1:11434; '
       'cd "$HOME"; [ -d "$L" ] && cd "$L"; [ -f "$L/.venv/bin/activate" ] && . "$L/.venv/bin/activate"; [ -d "$L/repo/.git" ] && cd "$L/repo"; true')
SPOKEN = [(r'\bLLM\b', 'L L M'), (r'\bIP\b', 'eye pee'), (r'\bPyPI\b', 'pie P I'), (r'\bGitHub\b', 'git hub'), (r'\bCPU\b', 'C P U'),
 (r'\buv\b', 'U V'), (r'\bNTP\b', 'N T P'), (r'\bBGP\b', 'B G P'), (r'\bIOS\b', 'I O S'), (r'\bJSON\b', 'jason'), (r'\bURL\b', 'U R L'),
 (r'\bAPI\b', 'A P I'), (r'\b0\.86\.2\b', 'zero point eighty six point two'), (r'\bCLI\b', 'C L I'), (r'\bRFC\b', 'R F C'), (r'\bYAML\b', 'yamel'),
 (r'\bLiteLLM\b', 'light L L M'), (r'\bpytest\b', 'pie test'), (r'\bASN\b', 'A S N'), (r'\bGPU\b', 'G P U')]
CHAPTERS = {'s01_intro': 'Intro: Aider, an AI pair programmer in your terminal, on a local model',
 's02_lab': 'The lab VM and the lab files', 's03_install': 'Installing Aider 0.86.2 and pytest with uv',
 's04_config': 'Configuring Aider for a local Qwen3 8B: model settings explained',
 's05_repo': 'A git repo with synthetic router configs, and the ground truth',
 's06_smoke': 'Smoke test: is thinking really off?',
 's07_naive': 'Scenario 1: a short, vague prompt',
 's08_structured': 'Scenario 2: a precise, structured prompt'}
SCENES = [
 ("s01_intro", "gui", [
  ("Welcome to Network Technician. Today we look at Aider, one of the best known open-source A I pair programming tools. Aider runs in your terminal, works inside a git repository, edits your files directly, and commits every change it makes, so you can always see and undo exactly what the A I did. We run it live inside a fresh Ubuntu 24.04 lab vee em, on a local qwen3:8b model through Ollama on the C P U, with no cloud keys and no G P U. If you want help with this kind of work, or you want to see what we do, head over to www.techtohire.com/about. " + CTA,
   ["act sleep 1"]),
  ("Our task is a real one for network engineers: a configuration drift checker. We give Aider an intended router config and the running config, and ask it to write a small Python tool that reports exactly what drifted: N T P servers, logging hosts, interface addresses and admin state, and static routes. Then we ask it for tests, a new feature, and tests for that feature.",
   ["act scroll 4", "act sleep 2"]),
  ("We will not hide anything. A small local model makes mistakes, and you will see every one of them, how we spot them, and how we steer Aider to fix them. That is the most useful part of this video: how to read what the A I gives you, and how to check it.",
   ["act scroll 4", "act sleep 2"]),
  ("Everything stays in the lab. The router configs are synthetic, with documentation addresses from R F C 5737 and private A S N numbers, and the model runs on the loopback address inside the vee em.",
   ["act sleep 2"]),
 ]),
 ("s02_lab", "term", [
  ("The lab vee em: Ubuntu 24.04, Python 3.12, git, and Ollama with qwen3:8b, about five gigabytes, on the loopback address. This vee em has eight C P U cores and no G P U, so expect each model answer to take minutes, not seconds. qwen three generates only about four tokens per second here.",
   ["say 'LAB ONLY: synthetic router configs, documentation addresses, local model on 127.0.0.1 inside this lab VM.'",
    "run 'lsb_release -ds; python3 --version; git --version; ollama --version; ollama list; nproc'", "hold 3"]),
  ("A fresh working folder with our lab files: four synthetic router configs, the pinned requirements, an Aider model settings file, a few prompt files, and a small wrapper script. These are our own files, linked in the description.",
   ["run 'mkdir -p ~/aider-lab && cd ~/aider-lab && cp -r ~/lab-kit/lab/* . && ls && ls fixtures prompts live'", "hold 4"]),
 ]),
 ("s03_install", "term", [
  ("We install the pinned Aider release, aider chat 0.86.2 from PyPI, plus pytest for the tests later. The stock Ubuntu image has no python3 venv package, so instead of installing system packages we use U V, the official Python package manager installer, to make a Python 3.12 environment. Aider pulls in quite a lot: LiteLLM to talk to many model providers, tree sitter parsers for its repository map, and a linter.",
   ["run 'clear'", "run 'cat requirements.txt'",
    "trun '{ echo \"=== INSTALL START ===\"; S=$(date +%s); curl -LsSf https://astral.sh/uv/install.sh | sh >/dev/null 2>&1; export PATH=\"$HOME/.local/bin:$PATH\"; uv --version; uv venv -q --python 3.12 .venv && uv pip install -q --python .venv/bin/python -r requirements.txt; echo \"=== INSTALL DONE in $(( $(date +%s) - S )) s ===\"; }'"]),
  ("Installed. Here are the versions: Aider, pytest, and the LiteLLM library that Aider uses under the hood to talk to Ollama.",
   ["run 'clear'", "run '. .venv/bin/activate; aider --version; pytest --version; uv pip list 2>/dev/null | grep -E \"^(aider-chat|litellm|pytest|tree-sitter) \"'", "hold 5"], {'pat': '=== INSTALL DONE', 'lead': 1}),
 ]),
 ("s04_config", "term", [
  ("Aider supports cloud models and local ones. For Ollama, the model name is ollama chat slash qwen3:8b, and Aider finds the server through the Ollama A P I base environment variable. The interesting part is this model settings file, which tunes how Aider uses this particular model.",
   ["run 'clear'", "run 'cp aider.model.settings.yml .aider.model.settings.yml && cat .aider.model.settings.yml'", "hold 4"]),
  ("Line by line. Edit format whole means the model sends back the complete file every time, instead of search and replace blocks. That costs more tokens, but small models get the diff format wrong much more often. Think false turns off qwen three's thinking mode, which would otherwise spend minutes writing hidden reasoning before every answer on this C P U. num c t x sets the context window to 8192 tokens, and a low temperature keeps the code more predictable.",
   ["hold 8"]),
  ("To keep the commands short on screen, we wrap the Aider call in a small script. Look at the flags: the model and the settings file, the whole edit format, map tokens zero, which turns off Aider's repository map because our repo is tiny and every token counts on a C P U, a fifteen minute timeout per model call, yes always so it runs without questions, and auto commits, so every edit becomes a git commit. We also turn off analytics the update check, and the release notes that Aider would otherwise open in a window on first run.",
   ["run 'clear'", "run 'cat live/ai.sh'", "hold 10"]),
 ]),
 ("s05_repo", "term", [
  ("Aider works inside a git repository, so we make one. We add a git ignore file so Aider's own history files stay out of the commits, copy in the four synthetic router configs, and make the first commit.",
   ["run 'clear'", "run 'mkdir -p repo && cd repo && git init -q -b main && git config user.name \"Demo User\" && git config user.email demo@example.invalid && cp ../gitignore .gitignore && cp -r ../fixtures . && git add .gitignore fixtures && git commit -q -m \"Initial commit: synthetic router config fixtures\" && git log --stat --oneline'", "hold 5"]),
  ("Before we ask the A I anything, we need the ground truth, so that we can judge its work. Here is a plain diff of the intended and the running config for the edge router. Read it carefully.",
   ["run 'clear'", "run 'cd ~/aider-lab/repo; diff fixtures/rtr-edge-01.intended.cfg fixtures/rtr-edge-01.running.cfg'", "hold 6"]),
  ("Seven real drift items. N T P server dot 11 is missing and dot 99 is extra. Logging host dot 20 is missing. Gigabit zero slash zero has the wrong address, dot 5 instead of dot 1. Gigabit zero slash one is shut down when it should be up. One static route is missing and one is extra. And the first line, the comment, differs too, but comments are not drift. Notice that the shutdown line on its own tells you nothing: you need to know which interface block it belongs to. That is exactly where a naive line diff fails.",
   ["hold 10"]),
  ("The second router, the core router, is our clean control case: only the comment line differs, so the correct answer for it is no drift at all. A checker that reports anything here is wrong.",
   ["run 'clear'", "run 'cd ~/aider-lab/repo; diff fixtures/rtr-core-02.intended.cfg fixtures/rtr-core-02.running.cfg'", "hold 5"]),
 ]),
 ("s06_smoke", "term", [
  ("First a smoke test, in ask mode, which answers questions without editing any file. We just ask for O K. The first call also loads qwen three into memory, so it is the slowest one.",
   ["run 'clear'", "run 'cat ../prompts/p0_smoke.txt'",
    "trun '{ echo \"=== SMOKE START ===\"; bash ../live/ai.sh --chat-mode ask --no-auto-commits --message-file ../prompts/p0_smoke.txt 2>&1 | sed -u \"s#$HOME#~#g\"; echo \"=== SMOKE DONE ===\"; }'"]),
  ("Aider prints its own header: the version, the model with its edit format, the git repo it found, and that the repository map is off. Then the answer, and the token count for the request and the reply.",
   ["hold 6"], {'pat': '=== SMOKE DONE', 'lead': 0}),
  ("A reply of just a couple of tokens means thinking is really off. With thinking on, qwen three would have sent back hundreds of hidden reasoning tokens even for O K.",
   ["hold 3"]),
 ]),
 ("s07_naive", "term", [
  ("Scenario one is how many people start: a short, vague request. Create a drift checker that compares the intended and running config and prints every drift. We add both edge router configs to the chat as read only files, so Aider can see them but not change them.",
   ["run 'clear'", "run 'cat ../prompts/p1a_naive.txt'",
    "trun '{ echo \"=== NAIVE START ===\"; bash ../live/ai.sh --read fixtures/rtr-edge-01.intended.cfg --read fixtures/rtr-edge-01.running.cfg --message-file ../prompts/p1a_naive.txt 2>&1 | sed -u \"s#$HOME#~#g\"; echo \"=== NAIVE DONE ===\"; }'"]),
  ("While qwen three works, what happens behind the scenes. Aider builds one prompt from its own system instructions for the whole edit format, the two read only files, and our request. It sends that to Ollama through LiteLLM, and streams the answer back. When the reply is complete, Aider pulls the file out of it, writes it to disk, and makes a git commit with a commit message that the model also writes. On this C P U, a reply of a few hundred tokens takes a few minutes.",
   [], {'pat': '=== NAIVE START ===', 'lead': 0}),
  ("A note on the token counts you will see. Tokens sent is the size of the prompt, mostly the configs and Aider's instructions. Tokens received is what the model wrote, and that is what costs time here, because generating is much slower than reading on a C P U.",
   []),
  ("This is a real failure, and a common one with small local models. qwen three fell into a repetition loop, writing the same two lines that skip comment lines, over and over, about three thousand tokens of it, until the reply was cut off in the middle of a line. Aider still saved and committed the broken file. Then its built in linter found the syntax error and started asking the model to fix it, which would have meant another long loop, so we stopped the run, the same as pressing control C. Running the tool ourselves confirms it: a syntax error on line 602, and a commit in the history that we can undo.",
   ["hold 2", "run 'clear'", "run 'python3 drift_checker.py fixtures/rtr-edge-01.intended.cfg fixtures/rtr-edge-01.running.cfg; echo \"--- core router:\"; python3 drift_checker.py fixtures/rtr-core-02.intended.cfg fixtures/rtr-core-02.running.cfg; git log --oneline'", "hold 12"], {'pat': '=== NAIVE DONE', 'lead': 0}),
 ]),
 ("s08_structured", "term", [
  ("Scenario two: a precise, structured request. This prompt names the four sections to parse, says how to report each one, warns against a flat line diff, and asks for a function we can test later. We wrote it after rehearsal runs in which the model took shortcuts or tripped over the interface blocks, so it also tells the model to reset the current interface name correctly. This time we add drift checker dot p y to the chat as an editable file, so Aider rewrites it.",
   ["run 'clear'", "run 'fold -s -w 170 ../prompts/p1_checker.txt'", "hold 8",
    "trun '{ echo \"=== STRUCT START ===\"; bash ../live/ai.sh drift_checker.py --read fixtures/rtr-edge-01.intended.cfg --read fixtures/rtr-edge-01.running.cfg --message-file ../prompts/p1_checker.txt 2>&1 | sed -u \"s#$HOME#~#g\"; echo \"=== STRUCT DONE ===\"; }'"]),
  ("This answer is longer, because the whole format means qwen three has to write out the complete new file, maybe a hundred lines, at about four tokens per second. That is the price of the more reliable format.",
   [], {'pat': '=== STRUCT START ===', 'lead': 0}),
  ("While we wait, a word on prompting a small model. A large cloud model often fills in the gaps of a vague request with sensible choices. An eight billion parameter model is much more literal. Name the data structures you want, the edge cases, the function signature and the output format, and it does far better. Think of it as writing a ticket for a junior engineer, not a wish.",
   []),
  ("And it happened again, in a new place. The reply stopped after about four hundred tokens, and Aider committed a 62 line file. Its linter flagged the last line as an undefined name and asked qwen three to fix it, and the fix looped too, repeating the same static route branch again and again, so after about twenty minutes we stopped it once more. Now look at what our own check shows: no output at all, and no error. The half written last line happens to be valid Python, and the file never calls its own main code, so the tool just exits quietly. A silent tool is worse than a crash, because it looks like no drift. Two runs, two loops: that is a pattern, not bad luck.",
   ["hold 2", "run 'clear'", "run 'python3 drift_checker.py fixtures/rtr-edge-01.intended.cfg fixtures/rtr-edge-01.running.cfg; echo \"--- core router:\"; python3 drift_checker.py fixtures/rtr-core-02.intended.cfg fixtures/rtr-core-02.running.cfg; git log --oneline'", "hold 12"], {'pat': '=== STRUCT DONE', 'lead': 0}),
 ]),
]

# ---- phase B (written after phase A live results: two repetition loops) ----
CHAPTERS.update({'s09_diagnose': 'Reading the failure: a silent, half-written file',
 's10_tune': "The fix: Qwen's recommended sampling for non-thinking mode",
 's11_retry': 'Scenario 3: same prompt, tuned settings, a clean chat'})
SCENES += [
 ("s09_diagnose", "term", [
  ("Before we fix anything, let us read what we have, the way you would review a junior engineer's change. The history shows two A I commits on top of our fixtures commit. Look at the last lines of the file: the same branch, copied again and again, and a final line that stops in the middle of a variable name.",
   ["run 'clear'", "run 'git log --oneline; wc -l drift_checker.py; tail -n 12 drift_checker.py'", "hold 8"]),
  ("And here is the proof that it is silent. The exit code is zero, and nothing is printed, for a router with seven drift items. If you wired this into a nightly job, it would report all clear every night. This is the most important habit with any A I coding tool: never trust it because it finished, trust it because you tested it against a known answer.",
   ["run 'clear'", "run 'python3 drift_checker.py fixtures/rtr-edge-01.intended.cfg fixtures/rtr-edge-01.running.cfg; echo \"exit code: $?\"'", "hold 6"]),
  ("Why does a model repeat itself? Each new token is chosen from what came before. Once a pattern has appeared a few times, repeating it becomes the most likely next step, and at a low temperature the model takes the most likely step almost every time. In the second run, the broken six hundred line file was in the chat too, so the model started out looking at a long, repetitive file. We did that on purpose, the way many people do, and it made things worse.",
   ["hold 4"]),
 ]),
 ("s10_tune", "term", [
  ("The fix comes from the model's own documentation. The Qwen team publishes recommended sampling settings for qwen three, and they differ by mode. With thinking turned off, they recommend a temperature of 0.7, top p of 0.8 and top k of 20, and they suggest a presence penalty of up to 2 if the model gets stuck in endless repetition. Our first settings file used a temperature of 0.2, which felt safe for code, but it is exactly the setting that lets a loop run on.",
   ["run 'clear'", "run 'cd ~/aider-lab; cat aider.model.settings.tuned.yml'", "hold 6"]),
  ("Here is the change as a diff. Temperature goes up to 0.7, top p and top k follow the recommendation, and the presence penalty is 1.5, which makes the model less likely to reuse tokens it has already written. We also add num predict, a hard cap of two thousand tokens per reply. A complete drift checker needs well under that, so the cap only matters if the model loops again, and then it stops it in about nine minutes instead of running into Aider's fifteen minute timeout.",
   ["run 'clear'", "run 'cd ~/aider-lab; diff .aider.model.settings.yml aider.model.settings.tuned.yml; cp aider.model.settings.tuned.yml .aider.model.settings.yml && echo \"active settings updated\"; cd repo'", "hold 8"]),
 ]),
 ("s11_retry", "term", [
  ("Scenario three: exactly the same structured prompt as before, with the tuned settings, and this time we do not add the broken file to the chat. We give Aider only the two read only configs. When qwen three replies with a whole new drift checker dot p y, Aider writes it over the broken one and commits it, so the history still shows every step.",
   ["run 'clear'", "run 'fold -s -w 170 ../prompts/p1_checker.txt'", "hold 4",
    "trun '{ echo \"=== RETRY START ===\"; bash ../live/ai.sh --read fixtures/rtr-edge-01.intended.cfg --read fixtures/rtr-edge-01.running.cfg --message-file ../prompts/p1_checker.txt 2>&1 | sed -u \"s#$HOME#~#g\"; echo \"=== RETRY DONE ===\"; }'"]),
  ("While it runs: changing sampling settings is not magic, it changes the odds. A higher temperature means more variety, which can also mean more small mistakes, so the checks we run afterwards matter just as much as before.",
   [], {'pat': '=== RETRY START ===', 'lead': 0}),
  ("This is also where Aider's design helps. Because every edit is a git commit, an experiment like this is cheap. If the result is worse, git shows you exactly what changed, and one revert takes you back. You never have to wonder what the A I touched.",
   []),
  ("Let us see what we got. The same check as always: both routers, against the seven known items and the clean core router.",
   ["hold 2", "run 'clear'", "run 'python3 drift_checker.py fixtures/rtr-edge-01.intended.cfg fixtures/rtr-edge-01.running.cfg; echo \"--- core router:\"; python3 drift_checker.py fixtures/rtr-core-02.intended.cfg fixtures/rtr-core-02.running.cfg; git log --oneline'", "hold 12"], {'pat': '=== RETRY DONE', 'lead': 0}),
 ]),
]

# ---- phase C (written after s11: 5 of 7 found, interfaces missed, route 'via' shows the mask) ----
CHAPTERS.update({'s12_review': 'Interpreting the output: 5 of 7, and a wrong label',
 's13_fix': 'Scenario 4: a targeted bug-fix prompt',
 's14_tests': 'Scenario 5: Aider writes pytest tests, and we run them'})
SCENES += [
 ("s12_review", "term", [
  ("No loop this time. With the tuned settings, qwen three wrote a complete 128 line file in under eight minutes, about a thousand tokens, and Aider committed it. The core router correctly shows no drift. Now compare the edge router output with our ground truth, item by item.",
   ["run 'clear'", "run 'python3 drift_checker.py fixtures/rtr-edge-01.intended.cfg fixtures/rtr-edge-01.running.cfg; echo \"items found: $(python3 drift_checker.py fixtures/rtr-edge-01.intended.cfg fixtures/rtr-edge-01.running.cfg | wc -l) of 7\"'", "hold 6"]),
  ("Both N T P items: correct. The logging host: correct. Both static routes are there, but read them closely: via 255.255.255.128. That is the subnet mask, not the next hop. The tool split the route line and took the wrong field, so a human reading this report would be misled. And the two interface items are missing completely: the wrong address on gigabit zero slash zero and the shutdown on gigabit zero slash one. Five of seven, and one of the five is mislabeled.",
   ["hold 6"]),
  ("Let us find out why in the code. The parser creates an entry for each interface, but nothing ever fills in the address or the shutdown state. The only place that looks at shutdown lines is inside the route branch, where it makes no sense. So every interface looks identical on both routers, and no interface drift can ever be reported.",
   ["run 'clear'", "run 'grep -n -E \"interface|shutdown|ip address|parts\\[\" drift_checker.py'", "hold 10"]),
 ]),
 ("s13_fix", "term", [
  ("Scenario four is the normal way to work with Aider after a first draft: a targeted fix request. We describe both bugs precisely, say what each config line means, and show the exact output format we want. This time we add drift checker dot p y to the chat, because now it is a good starting point rather than a broken one.",
   ["run 'clear'", "run 'fold -s -w 170 ../prompts/p5_fix.txt'", "hold 8",
    "trun '{ echo \"=== FIX START ===\"; bash ../live/ai.sh drift_checker.py --read fixtures/rtr-edge-01.intended.cfg --read fixtures/rtr-edge-01.running.cfg --message-file ../prompts/p5_fix.txt 2>&1 | sed -u \"s#$HOME#~#g\"; echo \"=== FIX DONE ===\"; }'"]),
  ("Notice that the prompt explains the network side, not just the Python. What a static route line looks like, which field is the next hop, and which lines belong to an interface block. The model knows Python well, but it does not know your intent. The domain knowledge is the part you bring.",
   [], {'pat': '=== FIX START ===', 'lead': 0}),
  ("Because the edit format is whole, the model sends the entire file back, even for a small fix. With a stronger model you could switch to the diff format and send only the changed blocks, which is much faster. With an eight billion parameter model on a C P U, whole is the safer choice.",
   []),
  ("Another twist. The first reply stopped early, after about seven hundred tokens, in the middle of a string, with no loop this time. Aider committed it, its linter caught the syntax error, and a second model call repaired it, and that one passed the lint check and was committed too. That sounds like a happy ending, but our own check prints nothing at all, again, on both routers. The repair reply left out the command line part of the file completely. A lint check only proves that the file is valid Python, not that it still does its job.",
   ["hold 2", "run 'clear'", "run 'python3 drift_checker.py fixtures/rtr-edge-01.intended.cfg fixtures/rtr-edge-01.running.cfg; echo \"--- core router:\"; python3 drift_checker.py fixtures/rtr-core-02.intended.cfg fixtures/rtr-core-02.running.cfg; git log --oneline | head -3'", "hold 12"], {'pat': '=== FIX DONE', 'lead': 0}),
 ]),
 ("s14_tests", "term", [
  ("Scenario five: tests. Checking the output by eye works once, but the next change could break it again. So we ask Aider for a pytest file that encodes our ground truth: seven items on the edge router, each one named, and no drift on the core router. Aider creates a new file, and we pass the checker as read only so the model can see the function it is testing without changing it.",
   ["run 'clear'", "run 'fold -s -w 170 ../prompts/p2_tests.txt'", "hold 6",
    "trun '{ echo \"=== TESTS START ===\"; bash ../live/ai.sh test_drift_checker.py --read drift_checker.py --message-file ../prompts/p2_tests.txt 2>&1 | sed -u \"s#$HOME#~#g\"; echo \"=== TESTS DONE ===\"; }'"]),
  ("Writing tests with the A I is useful, but there is a trap: a model can write tests that simply match whatever the code does today, bugs included. That is why our prompt names the expected values from the ground truth, instead of asking for tests in general.",
   [], {'pat': '=== TESTS START ===', 'lead': 0}),
  ("Now we run pytest in verbose mode.",
   ["hold 1", "run 'clear'", "run 'python -m pytest -v test_drift_checker.py 2>&1 | tail -n 30; git log --oneline | head -3'", "hold 12"], {'pat': '=== TESTS DONE', 'lead': 0}),
 ]),
]

# ---- phase D (written after s14: tests correct, 1 failed 6 != 7, 1 passed) ----
CHAPTERS.update({'s15_analyze': 'Interpreting the failing test: four bugs',
 's16_fix2': 'Scenario 6: fix with the failing test as evidence'})
SCENES += [
 ("s15_analyze", "term", [
  ("This time Aider did the job in under five minutes: two hundred fifty eight tokens for a compact test file. The history shows two commits for it, because the file did not exist yet: Aider first committed the new empty file, then the real tests. And the tests are good. They encode our ground truth exactly as we asked. One passed, the clean core router, and one failed: the checker found six items, not seven.",
   ["run 'clear'", "run 'cat test_drift_checker.py; git log --oneline | head -3'", "hold 8"]),
  ("Here is the failure in detail. Pytest prints the full list it got. Read the route lines: missing static route, route 203.0.113.128, via 255.255.255.128. The word route is where the prefix should be, the prefix is where the mask should be, and the mask is labeled as the next hop. That is an off by one error in splitting the line.",
   ["run 'clear'", "run 'python -m pytest -q test_drift_checker.py 2>&1 | tail -n 14 | fold -w 175'", "hold 10"]),
  ("And the code confirms four bugs. The route parser uses parts one, two and three instead of two, three and four. The interface address takes only the last word of the line, which is the mask, so both routers look the same on gigabit zero slash zero, and that is the missing seventh item. The list is not sorted, although our first prompt asked for it. And the end of the file shows there is no main function and no main guard any more, which is why the command line printed nothing.",
   ["run 'clear'", "run 'grep -n -E \"parts\\[[0-9]\\]|split\\(\\)\\[-1\\]|return drift|def main|__main__\" drift_checker.py; echo \"--- last lines:\"; tail -n 4 drift_checker.py'", "hold 12"]),
 ]),
 ("s16_fix2", "term", [
  ("Scenario six. We turn the evidence into a precise request: the exact list indexes for the route line, how to store the interface address, sort the result, and put the command line back. And this time we add the test file to the chat as read only, so the model can see exactly what is expected.",
   ["run 'clear'", "run 'fold -s -w 170 ../prompts/p6_fix2.txt'", "hold 8",
    "trun '{ echo \"=== FIX2 START ===\"; bash ../live/ai.sh drift_checker.py --read test_drift_checker.py --read fixtures/rtr-edge-01.running.cfg --message-file ../prompts/p6_fix2.txt 2>&1 | sed -u \"s#$HOME#~#g\"; echo \"=== FIX2 DONE ===\"; }'"]),
  ("Notice how the conversation changed over this video. We started with a one line wish. Now we hand the model exact field positions and a failing test. That is the real skill with a small model: you do the diagnosis, and the A I does the typing.",
   [], {'pat': '=== FIX2 START ===', 'lead': 0}),
  ("There is a reason to give the model the test file rather than just the error message. The test is the specification. It tells the model which strings have to appear in the output and how many items there are, so it has a concrete target instead of a guess.",
   []),
  ("Done. Now the full check: the command line on both routers, and then the test suite.",
   ["hold 2", "run 'clear'", "run 'python3 drift_checker.py fixtures/rtr-edge-01.intended.cfg fixtures/rtr-edge-01.running.cfg; echo \"--- core router:\"; python3 drift_checker.py fixtures/rtr-core-02.intended.cfg fixtures/rtr-core-02.running.cfg; python -m pytest -q test_drift_checker.py 2>&1 | tail -n 6 | fold -w 175; git log --oneline | head -3'", "hold 12"], {'pat': '=== FIX2 DONE', 'lead': 0}),
 ]),
]

# ---- phase E (written after s16: 7 of 7, 2 passed) ----
CHAPTERS.update({'s17_edge': 'Scenario 7: edge cases we test ourselves',
 's18_wrap': 'The whole session in numbers, and honest limits', 's19_outro': 'Wrap-up'})
SCENES += [
 ("s17_edge", "term", [
  ("Seven of seven, every item correct. The route lines now read prefix, mask, via next hop, the interface address shows both the address and the mask, the list is sorted, the core router reports no drift, and both tests pass. That took nine and a half minutes for this last call.",
   ["run 'clear'", "say 'LAB ONLY: synthetic router configs, documentation addresses, local model on 127.0.0.1 inside this lab VM.'", "hold 4"]),
  ("Now scenario seven: edge cases, without the A I. First we swap the arguments, giving the running config as the intended one. Every missing item should become extra, and the other way round, and the interface lines should flip. They do. That is a quick way to check that the logic is symmetric and not just tuned to one input.",
   ["run 'clear'", "run 'python3 drift_checker.py fixtures/rtr-edge-01.running.cfg fixtures/rtr-edge-01.intended.cfg; echo \"exit code: $?\"'", "hold 10"]),
  ("Second, a file that does not exist, and no arguments at all. The missing file gives a raw Python traceback and exit code one, instead of a clear message. No arguments prints a usage line, but with exit code zero. And notice that even the run with seven drift items exited with zero. For a person at a terminal that is fine. For a nightly job or a pipeline it is not, because a script cannot tell all clear from drift found.",
   ["run 'clear'", "run '{ python3 drift_checker.py fixtures/nope.cfg fixtures/rtr-edge-01.running.cfg; echo \"exit code: $?\"; } 2>&1 | sed \"s#$HOME#~#g\"; python3 drift_checker.py; echo \"exit code: $?\"'", "hold 10"]),
  ("Those are good next requests for Aider: a friendly error for a missing file, a non zero exit code when drift is found, and a J S O N output for automation. Each one is a small, precise change, which is exactly the size of task that works well with a small local model.",
   ["hold 3"]),
 ]),
 ("s18_wrap", "term", [
  ("Here is the complete history. Every step the A I took is a commit, including the broken ones, with commit messages that qwen three wrote itself. Nothing is hidden, and any step can be inspected or reverted.",
   ["run 'clear'", "run 'git log --oneline; git diff --stat 2a5c1cd HEAD'", "hold 10"]),
  ("The session in numbers. Seven Aider runs on camera, about eighty five minutes of model time on the C P U. Two runs fell into repetition loops and were stopped after about twenty minutes each. One reply was cut off and repaired by the lint step, which then dropped the command line. And the three runs that went well took between five and ten minutes each. The end result: a 158 line drift checker and a test file that agree with our ground truth.",
   ["hold 6"]),
  ("Honest limits. qwen3:8b on a C P U is slow, and at a low temperature it looped twice. The settings recommended by the Qwen team fixed that here, but it is not a guarantee. The checker only understands the four sections we described, in this simple config format. And every result in this video was checked by us, by running the tool and the tests against a known answer. With a large cloud model, the same steps would take seconds and need fewer corrections, but the habit of checking stays exactly the same.",
   ["hold 6"]),
 ]),
 ("s19_outro", "gui", [
  ("So, what did we learn? Aider 0.86.2 installed in seconds with U V, ran fully local against qwen3:8b through Ollama, and turned every edit into a git commit. Vague prompts and a low temperature led to loops. Precise prompts, the model's recommended sampling settings, a clean chat, and a test file as the specification led to a correct tool. Let the A I type, but do the diagnosis and the verification yourself.",
   ["act sleep 2", "act bash $FF scroll 3", "act sleep 2"]),
  ("The fixtures, the prompts, the settings files, the wrapper script and the outputs from this run are linked in the description. If you want help with this kind of work, or you want to see what we do, head over to www.techtohire.com/about. " + CTA + " Thanks for watching Network Technician.",
   ["act bash $FF key Home", "act sleep 3"]),
 ]),
]
