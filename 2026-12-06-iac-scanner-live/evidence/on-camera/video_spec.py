# iac-scanner live-lab video spec (phase A: s01-s08; phase B appended after the live run).
CTA = ("Please hit the thumbs up button, it will not cost you a thing, but it will really help the channel. "
       "I try to provide everyday relevant information to network engineers in their daily responsibilities. "
       "I would greatly appreciate it.")
URL = "https://github.com/alphacrack/iac-scanner"
ENV = ('K="$HOME/lab-kit"; L="$HOME/iac-lab"; FF="$HOME/lab-kit/lab/ffshow.sh"; '
       'export OLLAMA_HOST=http://127.0.0.1:11434 IAC_PROVIDER=ollama IAC_ANALYSIS_MODEL=qwen3:8b IAC_FIX_MODEL=qwen3:8b IAC_OLLAMA_REASONING=false; '
       'cd "$HOME"; [ -d "$L" ] && cd "$L"; true')
SPOKEN = [(r'\bIaC\b', 'infrastructure as code'), (r'\biac-scanner\b', 'I A C scanner'), (r'\biac-scan\b', 'I A C scan'),
 (r'\bLLM\b', 'L L M'), (r'\bIP\b', 'eye pee'), (r'\bIAM\b', 'I am'), (r'\bS3\b', 'S three'), (r'\bEBS\b', 'E B S'),
 (r'\bSSH\b', 'S S H'), (r'\bCDK\b', 'C D K'), (r'\bPyPI\b', 'pie P I'), (r'\bGitHub\b', 'git hub'), (r'\bCPU\b', 'C P U'),
 (r'\bAWS\b', 'A W S'), (r'\bJSON\b', 'jason'), (r'\bSARIF\b', 'sarif'), (r'\b0\.5\.0\b', 'zero point five point zero'),
 (r'\b0\.0\.0\.0/0\b', 'zero dot zero dot zero dot zero slash zero'), (r'\bHCL\b', 'H C L'), (r'\bKMS\b', 'K M S')]
CHAPTERS = {'s01_intro': 'Intro: AI findings and AI-written fixes for Terraform, lab only', 's02_lab': 'The lab VM and the risky synthetic Terraform',
 's03_install': 'Installing iac-scanner 0.5.0 and Checkov', 's04_patch': 'A disclosed opt-in patch: thinking off for local Ollama',
 's05_scan': 'Live scan and fix with local Qwen3 8B', 's06_findings': 'The findings and the AI-written fix',
 's07_rescan': 'Re-scanning the fixed copy', 's08_checkov': 'Deterministic cross-check with Checkov'}
SCENES = [
 ("s01_intro", "gui", [
  ("Welcome to Network Technician. Today we look at I A C scanner, an open-source Python tool that scans Terraform and A W S C D K code with a large language model, reports security findings, and also writes the fixed code for you. We run it live inside a fresh Ubuntu 24.04 lab vee em with a local qwen3:8b model through Ollama on the C P U, so no cloud A P I keys, and we check its work against Checkov, a rule based scanner. If you want help with this kind of work, or you want to see what we do, head over to www.techtohire.com/about. " + CTA,
   ["act sleep 1"]),
  ("The project says it complements rule based scanners rather than replacing them, and it warns that the fixed code is A I generated and must be reviewed before you use it. That is exactly what we will test.",
   ["act scroll 4", "act sleep 2"]),
  ("Very important: this is a lab. The Terraform file is synthetic, written for this demo. There is no cloud account, no credentials, and we never run terraform apply. Everything stays inside the lab vee em.",
   ["act sleep 2"]),
 ]),
 ("s02_lab", "term", [
  ("The lab vee em: Ubuntu 24.04, Python 3.12, and Ollama with qwen3:8b on the loopback address.",
   ["say 'LAB ONLY: synthetic Terraform, no cloud account, no credentials, no terraform apply.'",
    "run 'lsb_release -ds; python3 --version; curl -s http://127.0.0.1:11434/api/version; echo; ollama list'", "hold 2"]),
  ("We make a fresh working folder and copy in our lab files, then look at the risky Terraform. It has four deliberate problems: a security group open to S S H from anywhere, a public S3 bucket with every public access block turned off, an unencrypted E B S volume, and an I A M policy that allows every action on every resource.",
   ["run 'mkdir -p ~/iac-lab && cd ~/iac-lab && cp -r ~/lab-kit/lab/* . && ls'",
    "run 'clear'", "run 'grep -nE \"^# [0-9]|cidr_blocks|block_public|acl |encrypted|Action|Resource\" testdata/main.tf'", "hold 8"]),
 ]),
 ("s03_install", "term", [
  ("We install the pinned release from PyPI into a fresh virtual environment. The stock Ubuntu image has no python3 venv package, so instead of installing system packages we use U V, the official Python package manager installer, to create a Python 3.12 environment. In it go I A C scanner 0.5.0 with its local and rules extras, the Ollama connector, and Checkov 3.4.14 for the comparison.",
   ["run 'clear'", "run 'grep -v ^# requirements.txt'",
    "trun '{ echo \"=== INSTALL START ===\"; S=$(date +%s); curl -LsSf https://astral.sh/uv/install.sh | sh >/dev/null 2>&1; export PATH=\"$HOME/.local/bin:$PATH\"; uv --version; uv venv -q --python 3.12 .venv && uv pip install -q --python .venv/bin/python -r requirements.txt; echo \"=== INSTALL DONE in $(( $(date +%s) - S )) s ===\"; }'"]),
  ("Installed. Here are the versions we got.",
   ["run 'clear'", "run '.venv/bin/iac-scan --version; .venv/bin/checkov --version; $HOME/.local/bin/uv pip list --python .venv/bin/python 2>/dev/null | grep -E \"^(iac-scanner|langchain-ollama|ollama|checkov) \"'", "hold 4"], {'pat': '=== INSTALL DONE', 'lead': 1}),
 ]),
 ("s04_patch", "term", [
  ("One disclosed change. With qwen three on a C P U, thinking mode makes each call very slow, and the tool has no switch for it. This small opt in patch reads an environment variable and passes reasoning off to the Ollama client. Nothing changes unless the variable is set.",
   ["run 'clear'", "run 'cat patches/ollama-reasoning-env.patch'", "hold 4"]),
  ("We apply it to the installed package and set up a fully local environment: no cloud keys, Ollama as the provider, qwen3:8b for both analysis and fixes, and reasoning off.",
   ["run 'SITE_PACKAGES=$(.venv/bin/python -c \"import sysconfig; print(sysconfig.get_paths()[\\\"purelib\\\"])\"); patch -p1 --forward -d \"$SITE_PACKAGES\" < patches/ollama-reasoning-env.patch'",
    "run 'unset OPENAI_API_KEY ANTHROPIC_API_KEY GITHUB_TOKEN GH_TOKEN; export OLLAMA_HOST=http://127.0.0.1:11434 IAC_PROVIDER=ollama IAC_ANALYSIS_MODEL=qwen3:8b IAC_FIX_MODEL=qwen3:8b IAC_OLLAMA_REASONING=false; env | grep -E \"^(OLLAMA_HOST|IAC_)\" | sort'", "hold 3"]),
 ]),
 ("s05_scan", "term", [
  ("Now the live scan. One command parses the Terraform, sends it to the local model for analysis, and then asks the model to write a fixed version. We turn off the cache so every call really goes to the model, and we time it.",
   ["run 'clear'", "run 'env | grep -E \"^IAC_\" | sort; mkdir -p out/02-fixed-copy'",
    "trun '{ echo \"=== SCAN START ===\"; S=$(date +%s); .venv/bin/iac-scan scan testdata --provider ollama --format both --no-cache -o out/01-initial 2>&1 | sed \"s#$HOME#~#g\"; echo \"=== SCAN DONE in $(( $(date +%s) - S )) s ===\"; }'"]),
  ("While qwen three works on the C P U, a note on what it gets: the Terraform text and a prompt asking for structured findings. A second call then gets the code plus those findings and returns corrected code. Nothing is deployed anywhere.",
   [], {'pat': '=== SCAN START ===', 'lead': 0}),
  ("The scan is done.",
   ["hold 4"], {'pat': '=== SCAN DONE', 'lead': 0}),
 ]),
 ("s06_findings", "term", [
  ("Here are the findings from the report file, with the model's suggested remediation for each one.",
   ["run 'clear'", "run '.venv/bin/python live/show_findings.py out/01-initial/scan-report.json fix'", "hold 8"]),
  ("And here is the A I written fix, as a diff against the original file. Remember the project's own warning: review this before you use it.",
   ["run 'clear'", "run 'diff -u testdata/main.tf out/01-initial/fixed/main.tf | grep -E \"^[-+]\" | grep -vE \"^(---|\\+\\+\\+)\" | cut -c1-110 | head -45'", "hold 10"]),
 ]),
 ("s07_rescan", "term", [
  ("We copy the fixed file to its own folder, never over the original, and scan it again with the same local model, this time without asking for a fix.",
   ["run 'clear'", "run 'cp out/01-initial/fixed/main.tf out/02-fixed-copy/main.tf'",
    "trun '{ echo \"=== RESCAN START ===\"; S=$(date +%s); .venv/bin/iac-scan scan out/02-fixed-copy --provider ollama --no-fix --format both --no-cache -o out/02-rescan 2>&1 | sed \"s#$HOME#~#g\"; echo \"=== RESCAN DONE in $(( $(date +%s) - S )) s ===\"; }'"]),
  ("The re-scan is done.",
   ["run '.venv/bin/python live/show_findings.py out/02-rescan/scan-report.json'", "hold 4"], {'pat': '=== RESCAN DONE', 'lead': 0}),
 ]),
 ("s08_checkov", "term", [
  ("Now the deterministic cross check. Checkov runs fixed rules, with no model at all. First the original risky file.",
   ["run 'clear'", "run 'bash live/checkov_ids.sh testdata'", "hold 8"]),
  ("And the A I fixed copy.",
   ["run 'clear'", "run 'bash live/checkov_ids.sh out/02-fixed-copy'", "hold 8"]),
 ]),
]

# ---- phase B (written after the live phase A run) ----
CHAPTERS.update({'s09_review': 'Reviewing the AI fix: what to check before you use it', 's10_outro': 'Wrap-up'})
SCENES += [
 ("s09_review", "term", [
  ("So the live results: the local model found all four planted problems as five findings, two critical and three high, in about 403 seconds on the C P U including the fix. The re-scan of the fixed copy found zero, in 41 seconds. Checkov went from 25 failed checks to 8, and all four planted risks are gone. But the project tells us to review the fix, so let us do that.",
   ["run 'clear'", "say 'LAB ONLY: synthetic Terraform, nothing was deployed (no cloud account, no terraform apply).'",
    "run 'grep -nE \"^resource|cidr_blocks|encrypted|acl |Action|Resource \" out/01-initial/fixed/main.tf | cut -c1-140'", "hold 6"]),
  ("Three things stand out. First, the model renamed the resources, for example demo public bucket became demo private bucket. In a real Terraform state, a rename means destroy and recreate, unless you add moved blocks. Second, the new S S H range, 192.168.1.0/24, is a placeholder the model made up, so you must put in your real management range. Third, the I am policy now lists two actions the model guessed at. It is far better than a wildcard, but it is not your application's real permissions.",
   ["hold 10"]),
  ("And the model's re-scan said zero findings, while Checkov still reports eight hardening gaps, like no customer managed K M S key, no access logging and no versioning. So use the A I fix as a strong first draft, review the diff, and keep a rule based scanner like Checkov in the pipeline.",
   ["run 'clear'", "run 'grep -m1 \"Passed checks\" out/checkov_02-fixed-copy.txt; grep -E \"^Check: \" out/checkov_02-fixed-copy.txt | cut -c1-110'", "hold 8"]),
 ]),
 ("s10_outro", "gui", [
  ("So, what did we learn? I A C scanner, with a fully local qwen3:8b model, found every planted risk in our synthetic Terraform and wrote a fix that cleared all four, with no cloud account and no A P I keys. It is slow on a C P U, and the fix needs a human review, exactly as the project warns. Pair it with a rule based scanner and you get both explanations and a deterministic safety net.",
   ["act sleep 2", "act bash $FF scroll 3", "act sleep 2"]),
  ("The lab files, the helper scripts and the evidence from this run are linked in the description. Remember, keep this kind of testing to code and accounts you own. If you want help with this kind of work, or you want to see what we do, head over to www.techtohire.com/about. " + CTA + " Thanks for watching Network Technician.",
   ["act bash $FF key Home", "act sleep 3"]),
 ]),
]
