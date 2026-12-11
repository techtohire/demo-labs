# GPT Researcher live-lab video spec (phase A: s01-s07; phase B appended after the live run).
CTA = ("Please hit the thumbs up button, it will not cost you a thing, but it will really help the channel. "
       "I try to provide everyday relevant information to network engineers in their daily responsibilities. "
       "I would greatly appreciate it.")
URL = "https://github.com/assafelovic/gpt-researcher"
ENV = ('K="$HOME/lab-kit"; L="$HOME/gptr-lab"; FF="$HOME/lab-kit/lab/ffshow.sh"; export PATH="$HOME/.local/bin:$PATH"; '
       'cd "$HOME"; [ -d "$L" ] && cd "$L"; [ -f .venv/bin/activate ] && . .venv/bin/activate; true')
SPOKEN = [(r'\bGPT\b', 'G P T'), (r'\bLLM\b', 'L L M'), (r'\bIP\b', 'eye pee'), (r'\bOSPF\b', 'O S P F'), (r'\bIS-IS\b', 'I S I S'),
 (r'\bIGP\b', 'I G P'), (r'\bPyPI\b', 'pie P I'), (r'\bGitHub\b', 'git hub'), (r'\bCPU\b', 'C P U'), (r'\buv\b', 'U V'),
 (r'\bRFC\b', 'R F C'), (r'\b0\.17\.0\b', 'zero point seventeen'), (r'\bJSON\b', 'jason'), (r'\bURL\b', 'U R L')]
CHAPTERS = {'s01_intro': 'Intro: a research agent on local documents only', 's02_lab': 'The lab VM, the local models and the lab files',
 's03_install': 'Installing GPT Researcher 0.17.0', 's04_corpus': 'The fictional campus documents and the local-only settings',
 's05_run': 'Live research run on local Qwen3 8B', 's06_brief': 'The cited decision brief', 's07_verify': 'Checking every citation, and catching fake ones'}
SCENES = [
 ("s01_intro", "gui", [
  ("Welcome to Network Technician. Today we look at G P T Researcher, a popular open-source research agent that plans a research task, gathers sources, and writes a cited report. Normally it searches the web with a cloud model. We run it live inside a fresh Ubuntu 24.04 lab vee em on a local qwen3:8b model through Ollama on the C P U, with web search turned off, so it can only use a small set of local documents. If you want help with this kind of work, or you want to see what we do, head over to www.techtohire.com/about. " + CTA,
   ["act sleep 1"]),
  ("The question for the agent is a classic network design decision: O S P F or I S I S for a campus network. It has to write a decision brief, cite the local file behind every key fact, and we then check those citations ourselves.",
   ["act scroll 4", "act sleep 2"]),
  ("This is a lab. The campus, the hardware models and the prices are fictional, the addresses are documentation ranges, and no web search or cloud A P I is used. Everything stays inside the lab vee em.",
   ["act sleep 2"]),
 ]),
 ("s02_lab", "term", [
  ("The lab vee em: Ubuntu 24.04, Python 3.12, and Ollama on the loopback address with qwen3:8b. G P T Researcher also wants an embedding model, so we pull nomic embed text, which is about 274 megabytes.",
   ["say 'LAB ONLY: fictional local documents, web search disabled, no cloud API keys.'",
    "run 'lsb_release -ds; python3 --version; ollama list'",
    "trun '{ echo \"=== PULL START ===\"; ollama pull nomic-embed-text 2>&1 | tail -1; ollama list; echo \"=== PULL DONE ===\"; }'"]),
  ("Now a fresh working folder with our lab files: five fictional campus documents, a small runner script, and a citation checker. These are our own files, linked in the description.",
   ["run 'clear'", "run 'mkdir -p ~/gptr-lab/outputs && cd ~/gptr-lab && cp -r ~/lab-kit/lab/* . && ls && ls corpus'", "hold 3"], {'pat': '=== PULL DONE ===', 'lead': 1}),
 ]),
 ("s03_install", "term", [
  ("We install the pinned release from PyPI. The stock Ubuntu image has no python3 venv package, so instead of installing system packages we use U V, the official Python package manager installer, to make a Python 3.12 environment, then install G P T Researcher 0.17.0 and the Ollama connector.",
   ["run 'clear'", "run 'cat requirements.txt'",
    "trun '{ echo \"=== INSTALL START ===\"; S=$(date +%s); curl -LsSf https://astral.sh/uv/install.sh | sh >/dev/null 2>&1; export PATH=\"$HOME/.local/bin:$PATH\"; uv --version; uv venv -q --python 3.12 .venv && uv pip install -q --python .venv/bin/python -r requirements.txt; echo \"=== INSTALL DONE in $(( $(date +%s) - S )) s ===\"; }'"]),
  ("Installed. Here are the exact versions.",
   ["run 'clear'", "run '. .venv/bin/activate; uv pip list 2>/dev/null | grep -E \"^(gpt-researcher|langchain-ollama|ollama|langchain-community|langchain-core) \"'", "hold 4"], {'pat': '=== INSTALL DONE', 'lead': 1}),
 ]),
 ("s04_corpus", "term", [
  ("The documents describe a fictional campus called Northbridge: the topology, an O S P F assessment, an I S I S assessment, the operations and S L A requirements, and the hardware and licensing facts, including prices we will check later.",
   ["run 'clear'", "run 'wc -w corpus/*; sed -n 10,22p corpus/hardware-and-licensing.txt | cut -c1-200'", "hold 8"]),
  ("Our runner script sets G P T Researcher's own settings for local mode: every model points at Ollama, the report source is local documents, thinking is off for qwen three, and the token budgets are small so it fits a C P U. It also swaps the web retriever for one that returns nothing, so no web search can happen.",
   ["run 'clear'", "run 'sed -n 31,57p run_research.py; sed -n 216,225p run_research.py; grep -n \"retrievers = \" run_research.py'", "hold 8"]),
 ]),
 ("s05_run", "term", [
  ("Now the live run. We give it the research question and stream only the progress and timing lines. On the C P U this takes several minutes, mostly for writing the report.",
   ["run 'clear'", "run 'grep -A8 ^DEFAULT_QUERY run_research.py | cut -c1-150'",
    "trun '{ echo \"=== RESEARCH START ===\"; python run_research.py --corpus corpus --out-brief outputs/brief.md --out-timings outputs/timings.json 2>&1 | sed \"s#$HOME#~#g\" | tee outputs/run.log | grep --line-buffered -E \"^\\[local-research\\]|^\\[timing\\]|Research Run Complete|Total elapsed|conduct_research:|write_report:|Model calls|Web searches|Think tags|Brief written\"; echo \"=== RESEARCH DONE ===\"; }'"]),
  ("While it works, what is happening: first a planning pass, where the model reads the documents and decides on sub questions, then a long report writing pass that streams the brief. The dummy retriever records any search attempt instead of going to the web.",
   [], {'pat': '=== RESEARCH START ===', 'lead': 0}),
  ("The research run is done.",
   ["hold 5"], {'pat': '=== RESEARCH DONE', 'lead': 0}),
 ]),
 ("s06_brief", "term", [
  ("Here is the brief the agent wrote, with a local file name cited after each key fact.",
   ["run 'clear'", "run 'fold -s -w 175 outputs/brief.md | grep -v \"^$\" | head -42'", "hold 12"]),
  ("And the rest of it, ending with the references section.",
   ["run 'clear'", "run 'fold -s -w 175 outputs/brief.md | grep -v \"^$\" | sed -n 43,90p'", "hold 10"]),
 ]),
 ("s07_verify", "term", [
  ("Now we check the citations with our own verifier. It extracts every cited file name or link and checks that each one is a real file in the local corpus.",
   ["run 'clear'", "run 'python verify_citations.py --brief outputs/brief.md --corpus corpus --json outputs/citation_report.json | sed \"s#$HOME#~#g\"'", "hold 6"]),
  ("And a negative test, to prove the checker is not just saying yes. We copy the brief, add a citation to a file that does not exist and an outside web link, and check again. It should fail on both.",
   ["run 'clear'", "run 'cp outputs/brief.md outputs/tampered_brief.md; printf \"\\n- fake-bgp-study.txt\\n- https://example.com/ospf-guide\\n\" >> outputs/tampered_brief.md; python verify_citations.py --brief outputs/tampered_brief.md --corpus corpus | sed \"s#$HOME#~#g\"; echo \"Exit code: ${PIPESTATUS[0]}\"'", "hold 6"]),
 ]),
]

# ---- phase B (written after the live phase A run) ----
CHAPTERS.update({'s08_factcheck': 'Fact-checking the brief by hand: what the citation check misses', 's09_outro': 'Wrap-up'})
SCENES += [
 ("s08_factcheck", "term", [
  ("So the live run: about 394 seconds on the C P U, three model calls, zero web searches, no thinking tags, and a 513 word brief. Every one of its ten citations points at a real local file, so the checker passed. But a real file is not the same as the right file, so we check a few facts by hand.",
   ["run 'clear'", "say 'LAB ONLY: fictional Northbridge documents, local files only, no web search.'",
    "run 'grep -o \"Base License across all 42[^(]*(\\[[a-z-]*\\.txt\" outputs/brief.md; grep -l \"Base License\" corpus/*'", "hold 4",
    "run 'grep -o \"Area 0.0.0.0[^(]*(\\[[a-z-]*\\.txt\" outputs/brief.md | cut -c1-150; grep -l \"Area 0.0.0.0\" corpus/*'", "hold 4"]),
  ("Two misattributions. The brief says the Base License fact comes from the O S P F assessment, but it is only in the hardware and licensing file. And the single backbone area is cited to the topology file, but it is only in the O S P F assessment. The numbers themselves are right this time: 1,800 dollars per switch, 43,200 in total, and 114,000 in hardware plus 21,600 in licenses for the old switches.",
   ["hold 8"]),
  ("The bigger gap: the agent never cited the I S I S assessment at all, in a brief comparing O S P F with I S I S. That file lists real I S I S advantages: one protocol for both address families, 245 millisecond convergence in the lab, and isolation from I P spoofing, plus the training gap for the team. The brief also claims O S P F has more tooling, which is not in any of the documents. Its recommendation may still be reasonable, but it is one sided.",
   ["run 'clear'", "run 'grep -A2 uncited outputs/citation_report.json; grep -c isis-assessment outputs/brief.md'",
    "run 'grep -nE \"Single Protocol|245 ms|Security Isolation|Training Gap\" corpus/isis-assessment.txt | cut -c1-170'", "hold 10"]),
 ]),
 ("s09_outro", "gui", [
  ("So, what did we learn? G P T Researcher ran fully local with qwen3:8b on a C P U, with no web search and no cloud keys, and produced a readable, cited decision brief in under seven minutes. An automatic citation check is useful, it catches made up files and outside links, but it cannot tell you whether the right file was cited or whether the other side of the argument was left out. With a small local model, read the sources yourself before you act on the recommendation.",
   ["act sleep 2", "act bash $FF scroll 3", "act sleep 2"]),
  ("The lab documents, the runner, the citation checker and the evidence from this run are linked in the description. If you want help with this kind of work, or you want to see what we do, head over to www.techtohire.com/about. " + CTA + " Thanks for watching Network Technician.",
   ["act bash $FF key Home", "act sleep 3"]),
 ]),
]

# s06_brief take 1: the folded brief was only 40 lines, so the second half-view was empty; retaken as s06b_brief.
SCENES.insert([x[0] for x in SCENES].index('s06_brief') + 1, ("s06b_brief", "term", [
  ("Here is the brief the agent wrote, with a local file name cited after each key fact. First the introduction and the technical comparison.",
   ["run 'clear'", "run 'fold -s -w 175 outputs/brief.md | grep -v \"^$\" | sed -n 1,21p'", "hold 12"]),
  ("And the rest of it: the cost analysis, automation, the recommendation, and the references section.",
   ["run 'clear'", "run 'fold -s -w 175 outputs/brief.md | grep -v \"^$\" | sed -n 22,40p'", "hold 10"]),
 ]))
_BY = {x[0]: x for x in SCENES}
RETAKEN = [_BY['s06_brief']]
SCENES = [x for x in SCENES if x[0] != 's06_brief']
CHAPTERS['s06b_brief'] = CHAPTERS.pop('s06_brief')
