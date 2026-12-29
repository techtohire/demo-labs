# PyCQA Bandit 1.9.4 AI-Code SAST Admission Gate — Recording Walkthrough

## Opening CTA
Welcome! Before diving into this live PyCQA Bandit 1.9.4 AI-generated code SAST admission gate lab in GNS3, check out our comprehensive networking, automation, and security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for engineering guides and career mentorship.

## Demo Walkthrough Steps
1. Explain the 4-node, 3-zone forced SAST admission topology (`AI-Code-Agent -> Edge-FRR-FW -> Bandit-SAST-Gate -> Prod-Automation-Runner`).
2. Prove `Edge-FRR-FW` blocks direct deployment bypass from `AI-Code-Agent` to `Prod-Automation-Runner` (T1).
3. Submit a clean Python NetOps script (`safe_bgp_check.py`) and verify HTTP 200 deployment (T2).
4. Submit an AI-hallucinated `subprocess.Popen(..., shell=True)` script (`B602`) and an unsafe `eval()` / `yaml.load()` script (`B307`/`B506`) — watch Bandit block both cold with HTTP `403 SAST_POLICY_BLOCKED` (T3–T4).
5. Audit gateway stats, runner deployments, and WAN wire PCAP proving zero vulnerable code reached production (T5–T6).

## Closing CTA
Thanks for watching! Explore all our full-length networking and security courses on Udemy at https://www.udemy.com/user/ccai/ and visit https://www.techtohire.com/about for more hands-on labs.
