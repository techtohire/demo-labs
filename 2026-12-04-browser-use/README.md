# Browser Use — an autonomous AI browser agent disables a risky port-forward rule (local lab)

Companion lab for the Network Technician video: https://youtu.be/HUoTqIP4ei8

- Upstream project: https://github.com/browser-use/browser-use
- Upstream source copy: `upstream/browser-use/` (copied from https://github.com/browser-use/browser-use at commit `eb3a82a87d32605abe30041271023cb2b6cd5dc5`; tag 0.5.11)
- Pinned ref: `eb3a82a87d32605abe30041271023cb2b6cd5dc5`

## What the demo does

An AI browser agent is given one plain-English goal and drives a real web browser to carry it out. Using Browser Use, a popular open-source browser agent, a GPT-4.1 model takes control of a headless Chromium browser (the build that ships with Playwright) and works through a mock router and firewall admin console. The goal: find the inbound port-forwarding (NAT) rule that exposes RDP (Remote Desktop, TCP port 3389) to the internet, and disable it.

This is not a recorded macro. On every step the agent takes a screenshot of the page, sees the interactive elements, decides the next action, and checks its own work. In this run it navigates to the console, logs in with a password that is passed as a redacted secret and never sent to the model, recovers on its own from a failed first login, reads the full port-forwarding table, singles out the one rule exposing Remote Desktop, disables only that rule, and then reloads the page to verify the change really took effect. The other rules are left untouched.

Everything here is a synthetic lab run only on the loopback interface, with documentation-only addresses. You should only administer devices you own or are authorized to manage. All output is captured from a real run.

## What is synthetic or shimmed

- A mock SOHO router/firewall admin console served by a stdlib ThreadingHTTPServer on 127.0.0.1 (light-theme HTML,
  cookie login). A Port Forwarding page lists 5 inbound NAT rules (Web-HTTP, Web-HTTPS, RDP-Access, Game-UDP, VoIP-SIP);
  each row has a Disable/Enable button that really flips server-side state. RDP-Access forwards WAN 3389 -> an internal
  RFC5737 host (the target). Credentials and all IPs are synthetic.
- Goal handed to the agent: "find the inbound port-forward rule that exposes RDP (TCP 3389) and disable it, then verify."

> Only run these tools against systems you own. The demo uses loopback and synthetic data only. Private addresses and file paths in the captured logs were rewritten to documentation ranges and relative paths for publication.

## Installation

### Prerequisites

- OS: Linux (the demo ran on a Linux x86_64 machine; no Docker unless noted below).
- Python: Python 3.12 (as recorded in the run notes)
- An OpenAI-compatible LLM API key (the demo used `gpt-4.1` unless noted below). Set it as an environment variable; never commit it:

```bash
export OPENAI_API_KEY=your-key-here
```

- Python 3.12 venv.
- An OpenAI API key in the environment (box injects OPENAI_API_KEY; browser_use.ChatOpenAI(model="gpt-4.1") uses it).
- A Chromium binary. Browser Use (pre-1.0) uses Playwright, so `playwright install chromium` provides it.

### Install steps (as used in the demo)

**Install (the Playwright-era release — important, see Gotchas)**

1. `uv venv --python 3.12 bu_env`
2. `uv pip install --python bu_env/bin/python 'browser-use==0.5.11' pydantic-settings playwright`
3. `bu_env/bin/python -m playwright install chromium`
   (0.5.11 declares playwright>=1.52; the matching Chromium build lands in ~/.cache/ms-playwright.)

### Versions recorded

- Upstream: `eb3a82a87d32605abe30041271023cb2b6cd5dc5` (tag 0.5.11)
- Python / Node / tool versions mentioned in the notes: `Python 3.12`, `browser-use==0.5.11`, `playwright>=1.52`
- Exact package versions: version not recorded (pin them from the upstream project's requirements/lock file at the commit above).

## Run the lab

**Run**

Minimal runner (see run5.py in the lab):
```
from browser_use import Agent, BrowserSession, BrowserProfile, ChatOpenAI
llm = ChatOpenAI(model="gpt-4.1", temperature=0.0)
profile = BrowserProfile(headless=True, user_data_dir=None, disable_security=True, args=["--no-sandbox"])
session = BrowserSession(browser_profile=profile)
agent = Agent(task=GOAL, llm=llm, browser_session=session,
              sensitive_data={"admin_password": "<pw>"},   # redacted: shown as <secret>, never sent to model
              use_vision=True, register_new_step_callback=on_step)
history = await agent.run(max_steps=18)
```
- `sensitive_data={placeholder: value}` keeps the password out of the model context (the log shows `<secret>admin_password</secret>`).
- `register_new_step_callback(state, output, step)` lets you save a per-step screenshot (`state.screenshot`, base64) and the model's current_state (eval/memory/next_goal) + chosen actions.

## Files

- `lab/`: lab code, config and captured run output (small excerpts) from the demo.
- `upstream/browser-use/`: copy of the upstream repository (no `.git`) at `eb3a82a87d32605abe30041271023cb2b6cd5dc5`.
