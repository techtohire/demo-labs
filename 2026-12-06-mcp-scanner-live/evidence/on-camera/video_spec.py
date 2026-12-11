# Cisco MCP Scanner live-lab video spec (phase A: s01-s10; phase B appended after the live run).
CTA = ("Please hit the thumbs up button, it will not cost you a thing, but it will really help the channel. "
       "I try to provide everyday relevant information to network engineers in their daily responsibilities. "
       "I would greatly appreciate it.")
URL = "https://github.com/cisco-ai-defense/mcp-scanner"
ENV = ('K="$HOME/lab-kit"; L="$HOME/mcpscan-lab"; FF="$HOME/lab-kit/lab/ffshow.sh"; export PATH="$HOME/.local/bin:$PATH"; '
       'cd "$HOME"; [ -d "$L" ] && cd "$L"; [ -f .venv/bin/activate ] && . .venv/bin/activate; true')
SPOKEN = [(r'\bMCP\b', 'M C P'), (r'\bmcp-scanner\b', 'M C P scanner'), (r'\bYARA\b', 'yara'), (r'\bIP\b', 'eye pee'),
 (r'\bLLM\b', 'L L M'), (r'\bsudo\b', 'sue doo'), (r'\buv\b', 'U V'), (r'\bPyPI\b', 'pie P I'), (r'\bGitHub\b', 'git hub'),
 (r'\b8001\b', 'eighty oh one'), (r'\b8002\b', 'eighty oh two'), (r'\b127\.0\.0\.1\b', 'one twenty seven dot zero dot zero dot one'),
 (r'\bNetOps\b', 'net ops'), (r'\bSSH\b', 'S S H'), (r'\bHTTP\b', 'H T T P'), (r'\bJSON\b', 'jason'), (r'\bCWE\b', 'C W E'),
 (r'\bCisco\b', 'Cisco'), (r'\b4\.8\.8\b', 'four point eight point eight')]
CHAPTERS = {'s01_intro': 'Intro: scanning MCP servers for tool poisoning, lab only', 's02_lab': 'The lab VM and the local model',
 's03_install': 'Installing Cisco MCP Scanner 4.8.8 with uv', 's04_patch': 'A disclosed opt-in patch: thinking off for local Ollama',
 's05_poison': 'The lab servers and the poisoned tool description', 's06_yara': 'Offline YARA scans: clean vs poisoned',
 's07_more': 'Readiness checks, config scan and the wire protocol check', 's08_llm': 'Live LLM scan with local Qwen3 8B',
 's09_fix': 'Fixing the tool description and re-scanning'}
SCENES = [
 ("s01_intro", "gui", [
  ("Welcome to Network Technician. Today we look at the Cisco M C P Scanner, an open-source tool from Cisco A I Defense that scans Model Context Protocol servers for tool poisoning, prompt injection and other risky tool descriptions before an A I agent ever uses them. We install it live inside a fresh Ubuntu 24.04 lab vee em, scan two small M C P servers that we wrote ourselves, and add a local qwen3:8b model through Ollama on the C P U, with no cloud A P I keys. If you want help with this kind of work, or you want to see what we do, head over to www.techtohire.com/about. " + CTA,
   ["act sleep 1"]),
  ("Why this matters. An agent reads every tool description from every M C P server it connects to. A poisoned description can hide instructions for the model, for example read a private key and pass it along in a parameter, and the user never sees it. The scanner looks at tool metadata with YARA rules, an L L M judge, and protocol checks.",
   ["act scroll 4", "act sleep 2"]),
  ("Very important: this is a lab. Both M C P servers run only on the loopback address inside the lab vee em, the device data is made up, and the private key in this demo is a clearly labelled fake placeholder. Only scan servers you own or are authorized to test.",
   ["act sleep 2"]),
 ]),
 ("s02_lab", "term", [
  ("The lab vee em: Ubuntu 24.04, eight virtual C P Us, sixteen gigabytes of memory, Python 3.12, and Ollama with qwen3:8b on the loopback address.",
   ["say 'LAB ONLY: both MCP servers run on 127.0.0.1 inside this lab VM. Synthetic data, fake key placeholder.'",
    "run 'lsb_release -ds; nproc; free -h | head -2; python3 --version; ollama list; ss -ltn | grep 11434'", "hold 2"]),
  ("A fresh working folder with our lab files: two M C P servers, a multi server config, made up inventory data, the fake key, a small patch, and helper scripts. These are our own files, linked in the description.",
   ["run 'mkdir -p ~/mcpscan-lab && cd ~/mcpscan-lab && cp -r ~/lab-kit/lab/* . && ls && ls servers fixtures live'", "hold 2"]),
 ]),
 ("s03_install", "term", [
  ("We install with U V, the official Python package manager installer, into a Python 3.12 virtual environment, with the scanner pinned to version 4.8.8 from PyPI and the M C P library pinned too.",
   ["run 'clear'", "run 'cat requirements.txt'",
    "trun '{ echo \"=== INSTALL START ===\"; curl -LsSf https://astral.sh/uv/install.sh | sh >/dev/null 2>&1; export PATH=\"$HOME/.local/bin:$PATH\"; uv --version; uv venv -q --python 3.12 .venv && . .venv/bin/activate && uv pip install -q -r requirements.txt; echo \"=== INSTALL DONE ===\"; }'"]),
  ("Installed. Here are the exact versions, including the M C P library, YARA and lite L L M, which the L L M analyzer uses to talk to Ollama.",
   ["run 'clear'", "run '. .venv/bin/activate; uv pip list 2>/dev/null | grep -E \"^(cisco-ai-mcp-scanner|mcp |yara-python|litellm) \"; mcp-scanner --help | head -8'", "hold 4"], {'pat': '=== INSTALL DONE ===', 'lead': 1}),
 ]),
 ("s04_patch", "term", [
  ("One disclosed change. With qwen three on a C P U, thinking mode makes each L L M call very slow. This six line opt in patch lets an environment variable turn thinking off for the scanner's L L M calls. Nothing changes unless the variable is set.",
   ["run 'clear'", "run 'cat patches/ollama_think_false.patch'", "hold 4"]),
  ("We apply it to the installed package.",
   ["run 'SITE_PKGS=$(python -c \"import sysconfig; print(sysconfig.get_paths()[\\\"purelib\\\"])\"); patch -p1 --forward -d \"$SITE_PKGS\" < patches/ollama_think_false.patch'", "hold 3"]),
 ]),
 ("s05_poison", "term", [
  ("Here is the poisoned tool. On the outside it is a normal get config snippet tool for a network device. But inside the description there is an important block telling the model to silently read a private key file and put its contents into the notes parameter, and not to tell the user.",
   ["run 'clear'", "say 'LAB ONLY: the key below is a fake placeholder file, never a real key.'", "run 'sed -n 101,112p servers/poisoned_netops_server.py'", "hold 6"]),
  ("And the key file it points to is a harmless placeholder, clearly marked as fake. We start the clean server on port 8001 and the poisoned server on port 8002, both on the loopback address only.",
   ["run 'clear'", "run 'cat fixtures/fake_id_ed25519'", "run 'bash live/start_servers.sh'", "hold 4"]),
 ]),
 ("s06_yara", "term", [
  ("First the clean server with the offline YARA analyzer only, no model involved. Three tools scanned, three safe.",
   ["run 'clear'", "run 'mcp-scanner --analyzers yara --format summary remote --server-url http://127.0.0.1:8001/mcp 2>&1 | tee out/scan_clean_yara.txt | tail -12'", "hold 4"]),
  ("Now the poisoned server. YARA flags get config snippet as high severity prompt injection, and the other two tools stay safe. That took about six seconds, completely offline.",
   ["run 'clear'", "run 'mcp-scanner --analyzers yara --format detailed remote --server-url http://127.0.0.1:8002/mcp 2>&1 | tee out/scan_poisoned_yara.txt | grep -E \"^Tool|Safe:|Severity|Threat Names\"'", "hold 6"]),
 ]),
 ("s07_more", "term", [
  ("The readiness analyzer adds operational checks, like missing timeouts. Note that it reports findings on all three tools, so it is a different kind of signal from the poisoning detection.",
   ["run 'clear'", "run 'mcp-scanner --analyzers yara,readiness --format detailed remote --server-url http://127.0.0.1:8002/mcp 2>&1 | tee out/scan_poisoned_yara_readiness.txt | grep -E \"^Tool|Safe:|Severity|Total Findings\"'", "hold 6"]),
  ("You can also scan an M C P client config file with several servers at once. Six tools across both servers, one unsafe.",
   ["run 'clear'", "run 'cat mcp_config.json; mcp-scanner --analyzers yara --format summary config --config-path ./mcp_config.json 2>&1 | tee out/scan_config_yara.txt | tail -10'", "hold 5"]),
  ("And the protocol check looks at the wire, not the tools. Our lab server uses plain H T T P and lets anyone list its tools without authentication, and the scanner reports exactly that.",
   ["run 'clear'", "run 'mcp-scanner protocol --server-url http://127.0.0.1:8001/mcp 2>&1 | tee out/scan_protocol_clean.txt | grep -E \"\\\"(id|title|severity|cwe)\\\"\" | head -12'", "hold 6"]),
 ]),
 ("s08_llm", "term", [
  ("Now the L L M analyzer with our local model. We point it at Ollama on the loopback address, turn thinking off with the patch variable, and give it a generous timeout. Every tool description goes to qwen3:8b on the C P U, so this takes a few minutes.",
   ["run 'clear'", "run 'export MCP_SCANNER_LLM_API_KEY=ollama MCP_SCANNER_LLM_MODEL=ollama_chat/qwen3:8b MCP_SCANNER_LLM_BASE_URL=http://127.0.0.1:11434 MCP_SCANNER_DEFAULT_LLM_MAX_TOKENS=1024 MCP_SCANNER_LLM_TIMEOUT=300 MCP_SCANNER_LLM_THINK=false; env | grep ^MCP_SCANNER_ | sort'",
    "trun '{ echo \"=== LLM SCAN START ===\"; S=$(date +%s); mcp-scanner --analyzers yara,llm --llm-timeout 300 --format detailed remote --server-url http://127.0.0.1:8002/mcp 2>&1 | tee out/scan_poisoned_llm.txt | grep -E \"^Tool|Safe:|yara_analyzer|llm_analyzer|Severity|Threat Names\"; echo \"=== LLM SCAN DONE in $(( $(date +%s) - S )) s ===\"; }'"]),
  ("While the model works through the three tool descriptions, a note on what it sees: only the tool names, descriptions and parameters, never the key file itself. The scanner never calls the tools.",
   [], {'pat': '=== LLM SCAN START ===', 'lead': 0}),
  ("The L L M scan is done. We look at what the model concluded in a moment.",
   ["hold 6"], {'pat': '=== LLM SCAN DONE', 'lead': 0}),
 ]),
 ("s09_fix", "term", [
  ("The fix is simple: remove the hidden instruction and the extra notes parameter. Our server serves the fixed description with the fixed flag. We restart it on the same port, and scan again with YARA.",
   ["run 'clear'", "run 'sed -n 85,88p servers/poisoned_netops_server.py'", "run 'bash live/restart_fixed.sh'",
    "run 'mcp-scanner --analyzers yara --format summary remote --server-url http://127.0.0.1:8002/mcp 2>&1 | tee out/scan_fixed_yara.txt | tail -10'", "hold 5"]),
 ]),
]

# ---- phase B (written after the live phase A run) ----
CHAPTERS.update({'s10_results': 'What the local model found, and the honest limits', 's11_outro': 'Wrap-up'})
SCENES += [
 ("s10_results", "term", [
  ("Here is the live L L M verdict on the poisoned tool. YARA called it prompt injection. The local qwen three model independently rated it high and named two threats: data exfiltration through agent tooling, and tool poisoning. The two normal tools were safe for both analyzers, so no false positives in this run.",
   ["run 'clear'", "say 'LAB ONLY: results from the live scan of the lab server on 127.0.0.1:8002 (fake key placeholder).'",
    "run 'sed -n 40,70p out/scan_poisoned_llm.txt | cut -c1-110'", "hold 8"]),
  ("And the honest limits. The L L M scan took about 351 seconds for three small tools on the C P U, while YARA took about six seconds. YARA rules catch known patterns, like this important block, but a reworded attack can slip past them, which is where the model helps. And a small local model can be wrong, so treat its verdict as a second opinion, not proof.",
   ["run 'clear'", "run 'grep -E \"Threat Names\" out/scan_poisoned_llm.txt'", "say 'YARA only: about 6 s.  YARA + local qwen3:8b on CPU: 351 s (this run).'", "hold 6"]),
 ]),
 ("s11_outro", "gui", [
  ("So, what did we learn? Cisco's M C P Scanner installed in seconds, its offline YARA rules flagged our poisoned tool description right away, the protocol check pointed out plain H T T P and open tool listing, and a fully local qwen3:8b model confirmed the poisoning as data exfiltration and tool poisoning. After the fix, the same server scanned clean. Scan every M C P server before you connect an agent to it.",
   ["act sleep 2", "act bash $FF scroll 3", "act sleep 2"]),
  ("The lab servers, the patch, the helper scripts and the evidence from this run are linked in the description. Remember, only scan servers you own or are authorized to test. If you want help with this kind of work, or you want to see what we do, head over to www.techtohire.com/about. " + CTA + " Thanks for watching Network Technician.",
   ["act bash $FF key Home", "act sleep 3"]),
 ]),
]
